variable "config_file_profile" {
  default     = "aditest"
  description = "OCI config file profile to use for Terraform authentication."
}

provider "oci" {
  region              = var.region
  config_file_profile = var.config_file_profile
}

# ---------------------------------------------------------------------------
# OCIR Repository (Managed externally or manually created if permissions lack)
# ---------------------------------------------------------------------------

# resource "oci_artifacts_container_repository" "control_plane" {
#   compartment_id = var.compartment_id
#   display_name   = var.app_name
#   is_public      = false
# }

data "oci_objectstorage_namespace" "this" {
  compartment_id = var.compartment_id
}

# ---------------------------------------------------------------------------
# Networking (If not provided)
# ---------------------------------------------------------------------------

resource "oci_core_vcn" "this" {
  count          = var.vcn_id == "" ? 1 : 0
  cidr_block     = "10.0.0.0/16"
  compartment_id = var.compartment_id
  display_name   = "${var.app_name}-vcn"
}

resource "oci_core_internet_gateway" "this" {
  count          = var.vcn_id == "" ? 1 : 0
  compartment_id = var.compartment_id
  vcn_id         = oci_core_vcn.this[0].id
  display_name   = "${var.app_name}-igw"
}

resource "oci_core_route_table" "this" {
  count          = var.vcn_id == "" ? 1 : 0
  compartment_id = var.compartment_id
  vcn_id         = oci_core_vcn.this[0].id
  display_name   = "${var.app_name}-rt"

  route_rules {
    destination       = "0.0.0.0/0"
    destination_type  = "CIDR_BLOCK"
    network_entity_id = oci_core_internet_gateway.this[0].id
  }
}

resource "oci_core_subnet" "this" {
  count          = var.subnet_id == "" ? 1 : 0
  cidr_block     = "10.0.1.0/24"
  compartment_id = var.compartment_id
  vcn_id         = var.vcn_id == "" ? oci_core_vcn.this[0].id : var.vcn_id
  route_table_id = var.vcn_id == "" ? oci_core_route_table.this[0].id : null
  display_name   = "${var.app_name}-subnet"
}

# ---------------------------------------------------------------------------
# ADs and Locals
# ---------------------------------------------------------------------------

data "oci_identity_availability_domains" "ads" {
  compartment_id = var.tenancy_ocid
}

variable "log_group_id" {
  default     = ""
  description = "Existing Log Group ID. If empty, a new one will be created (if permitted)."
}

locals {
  net_comp_id   = var.network_compartment_id == "" ? var.compartment_id : var.network_compartment_id
  use_subnet_id = var.subnet_id == "" ? oci_core_subnet.this[0].id : var.subnet_id
  ads_list      = data.oci_identity_availability_domains.ads.availability_domains != null ? data.oci_identity_availability_domains.ads.availability_domains : []
  ad_name       = length(local.ads_list) > 0 ? local.ads_list[var.availability_domain_number - 1].name : ""

  # Add a unique suffix for tenancy-level resources to avoid collisions
  unique_suffix = substr(var.tenancy_ocid, -8, -1)

  # Compartments that contain OCI-DEMO components.
  policy_compartment_ids = distinct(compact([
    var.compartment_id,
    var.network_compartment_id,
    var.security_compartment_id,
    var.observability_compartment_id,
    var.database_compartment_id,
    var.cyberrange_compartment_id,
  ]))

  control_plane_policy_statements = var.enable_tenancy_wide_policy ? [
    "Allow dynamic-group ${oci_identity_dynamic_group.control_plane.name} to manage all-resources in tenancy",
    "Allow dynamic-group ${oci_identity_dynamic_group.control_plane.name} to inspect compartments in tenancy",
    ] : concat(
    [
      for comp_id in local.policy_compartment_ids :
      "Allow dynamic-group ${oci_identity_dynamic_group.control_plane.name} to manage all-resources in compartment id ${comp_id}"
    ],
    [
      "Allow dynamic-group ${oci_identity_dynamic_group.control_plane.name} to read all-resources in tenancy",
      "Allow dynamic-group ${oci_identity_dynamic_group.control_plane.name} to inspect compartments in tenancy",
      "Allow dynamic-group ${oci_identity_dynamic_group.control_plane.name} to manage repos in tenancy",
    ],
  )
}

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

resource "oci_logging_log_group" "this" {
  count          = var.log_group_id == "" ? 1 : 0
  compartment_id = var.compartment_id
  display_name   = "${var.app_name}-logs"
}

locals {
  use_log_group_id = var.log_group_id == "" ? oci_logging_log_group.this[0].id : var.log_group_id
}

resource "oci_logging_log" "apigw_access" {
  count        = var.create_apigw ? 1 : 0
  display_name = "${var.app_name}-apigw-access"
  log_group_id = local.use_log_group_id
  log_type     = "SERVICE"

  configuration {
    source {
      category    = "access"
      resource    = oci_apigateway_gateway.this[0].id
      service     = "apigateway"
      source_type = "OCISERVICE"
    }
  }
}

resource "oci_logging_log" "apigw_exec" {
  count        = var.create_apigw ? 1 : 0
  display_name = "${var.app_name}-apigw-exec"
  log_group_id = local.use_log_group_id
  log_type     = "SERVICE"

  configuration {
    source {
      category    = "execution"
      resource    = oci_apigateway_gateway.this[0].id
      service     = "apigateway"
      source_type = "OCISERVICE"
    }
  }
}

# ---------------------------------------------------------------------------
# Compute VM — Platform Image (Oracle Linux 9)
# ---------------------------------------------------------------------------

data "oci_core_images" "ol9" {
  compartment_id           = var.compartment_id
  operating_system         = "Oracle Linux"
  operating_system_version = "9"
  shape                    = var.vm_shape
  sort_by                  = "TIMECREATED"
  sort_order               = "DESC"
}

# ---------------------------------------------------------------------------
# Compute VM — Network Security Group (SSH + API)
# ---------------------------------------------------------------------------

resource "oci_core_network_security_group" "control_plane" {
  compartment_id = var.compartment_id
  vcn_id         = var.vcn_id == "" ? oci_core_vcn.this[0].id : var.vcn_id
  display_name   = "${var.app_name}-nsg"
}

resource "oci_core_network_security_group_security_rule" "ssh_ingress" {
  network_security_group_id = oci_core_network_security_group.control_plane.id
  direction                 = "INGRESS"
  protocol                  = "6" # TCP
  source                    = "0.0.0.0/0"
  source_type               = "CIDR_BLOCK"
  description               = "SSH access"

  tcp_options {
    destination_port_range {
      min = 22
      max = 22
    }
  }
}

resource "oci_core_network_security_group_security_rule" "api_ingress" {
  network_security_group_id = oci_core_network_security_group.control_plane.id
  direction                 = "INGRESS"
  protocol                  = "6" # TCP
  source                    = "0.0.0.0/0"
  source_type               = "CIDR_BLOCK"
  description               = "Control Plane API (port 8000)"

  tcp_options {
    destination_port_range {
      min = 8000
      max = 8000
    }
  }
}

resource "oci_core_network_security_group_security_rule" "egress_all" {
  network_security_group_id = oci_core_network_security_group.control_plane.id
  direction                 = "EGRESS"
  protocol                  = "all"
  destination               = "0.0.0.0/0"
  destination_type          = "CIDR_BLOCK"
  description               = "Allow all egress"
}

# ---------------------------------------------------------------------------
# Compute VM — Instance
# ---------------------------------------------------------------------------

resource "oci_core_instance" "control_plane" {
  compartment_id      = var.compartment_id
  availability_domain = local.ad_name
  display_name        = "${var.app_name}-vm"
  shape               = var.vm_shape

  shape_config {
    memory_in_gbs = var.vm_memory_gbs
    ocpus         = var.vm_ocpus
  }

  source_details {
    source_type = "image"
    source_id   = data.oci_core_images.ol9.images[0].id
  }

  agent_config {
    is_management_disabled = false
    is_monitoring_disabled = false
    plugins_config {
      desired_state = "ENABLED"
      name          = "Compute Instance Monitoring"
    }
    plugins_config {
      desired_state = "ENABLED"
      name          = "Compute Instance Run Command"
    }
    plugins_config {
      desired_state = "ENABLED"
      name          = "Vulnerability Scanning"
    }
    plugins_config {
      desired_state = "ENABLED"
      name          = "OS Management Service Agent"
    }
    plugins_config {
      desired_state = "ENABLED"
      name          = "Management Agent"
    }
    plugins_config {
      desired_state = "ENABLED"
      name          = "Custom Logs Monitoring"
    }
  }

  create_vnic_details {
    subnet_id        = local.use_subnet_id
    assign_public_ip = true
    display_name     = "${var.app_name}-vnic"
    nsg_ids          = [oci_core_network_security_group.control_plane.id]
  }

  metadata = {
    ssh_authorized_keys = file(pathexpand(var.ssh_public_key_path))
    user_data = base64encode(templatefile("${path.module}/cloud-init.yaml.tftpl", {
      region                 = var.region
      namespace              = data.oci_objectstorage_namespace.this.namespace
      compartment_id         = var.compartment_id
      tenancy_ocid           = var.tenancy_ocid
      image_url              = var.image_url
      git_repo_url           = var.git_repo_url
      mgmt_agent_install_key = var.mgmt_agent_install_key
      mgmt_agent_package_url = var.mgmt_agent_package_url
    }))
  }
}

# ---------------------------------------------------------------------------
# API Gateway
# ---------------------------------------------------------------------------

resource "oci_apigateway_gateway" "this" {
  count          = var.create_apigw ? 1 : 0
  compartment_id = local.net_comp_id
  endpoint_type  = "PUBLIC"
  subnet_id      = local.use_subnet_id
  display_name   = "${var.app_name}-gateway"
}

resource "oci_apigateway_deployment" "this" {
  count          = var.create_apigw ? 1 : 0
  compartment_id = local.net_comp_id
  gateway_id     = oci_apigateway_gateway.this[0].id
  path_prefix    = "/control"
  display_name   = "${var.app_name}-deployment"

  specification {
    routes {
      path    = "/{path*}"
      methods = ["ANY"]
      backend {
        type = "HTTP_BACKEND"
        url  = "http://${oci_core_instance.control_plane.private_ip}:8000/$${request.path[1]}"
      }
    }
  }
}

# ---------------------------------------------------------------------------
# Identity (Dynamic Group & Policy)
# ---------------------------------------------------------------------------

resource "oci_identity_dynamic_group" "control_plane" {
  compartment_id = var.tenancy_ocid
  description    = "Dynamic group for OCI Demo Control Plane Compute VM"
  matching_rule  = "ALL {resource.type = 'instance', resource.id = '${oci_core_instance.control_plane.id}'}"
  name           = "${var.app_name}-dg-${local.unique_suffix}"
}

resource "oci_identity_policy" "control_plane_policy" {
  compartment_id = var.tenancy_ocid
  description    = "Policy for Control Plane VM to orchestrate deployments across all demo compartments"
  name           = "${var.app_name}-policy-${local.unique_suffix}"
  statements     = local.control_plane_policy_statements
}

# ---------------------------------------------------------------------------
# WAF
# ---------------------------------------------------------------------------

resource "oci_waf_web_app_firewall_policy" "this" {
  count          = var.create_waf ? 1 : 0
  compartment_id = var.compartment_id
  display_name   = "${var.app_name}-waf-policy"

  actions {
    name = "CHECK"
    type = "CHECK"
  }
}
