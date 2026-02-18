variable "tenancy_ocid" {}
variable "region" {}
variable "compartment_id" {}

variable "app_name" {
  default = "oci-demo-control-plane"
}

variable "image_url" {
  description = "The OCIR URL of the control plane image (used by cloud-init to tag the build)"
  default     = ""
}

variable "vcn_id" {
  default     = ""
  description = "Existing VCN ID. If empty, a new VCN will be created."
}

variable "subnet_id" {
  default     = ""
  description = "Existing Subnet ID. If empty, a new Subnet will be created."
}

variable "availability_domain_number" {
  default = 1
}

# ---------------------------------------------------------------------------
# Compute VM Variables
# ---------------------------------------------------------------------------

variable "vm_shape" {
  default     = "VM.Standard.E5.Flex"
  description = "Compute VM shape. E5.Flex has available quota in this tenancy."
}

variable "vm_ocpus" {
  default     = 1
  description = "Number of OCPUs for the Compute VM."
}

variable "vm_memory_gbs" {
  default     = 8
  description = "Memory in GBs for the Compute VM."
}

variable "ssh_public_key_path" {
  default     = "~/.ssh/id_rsa.pub"
  description = "Path to SSH public key for VM access."
}

variable "git_repo_url" {
  default     = "https://github.com/adibirzu/OCI-DEMO"
  description = "Git repository URL to clone on the VM for building the control plane."
}

# ---------------------------------------------------------------------------
# Management Agent Variables
# ---------------------------------------------------------------------------

variable "mgmt_agent_install_key" {
  default     = ""
  description = "OCI Management Agent install key value. If empty, agent install is skipped in cloud-init."
}

variable "mgmt_agent_package_url" {
  default     = ""
  description = "Download URL for the OCI Management Agent RPM package."
}

variable "network_compartment_id" {
  default     = ""
  description = "Compartment for networking resources. Falls back to compartment_id."
}

variable "security_compartment_id" {
  default     = ""
  description = "Compartment for C1 security resources. Falls back to compartment_id when empty."
}

variable "observability_compartment_id" {
  default     = ""
  description = "Compartment for C2/C14 observability resources. Falls back to compartment_id when empty."
}

variable "database_compartment_id" {
  default     = ""
  description = "Compartment for C7/C15 database resources. Falls back to compartment_id when empty."
}

variable "cyberrange_compartment_id" {
  default     = ""
  description = "Compartment for C5/C7 cyberrange resources. Falls back to compartment_id when empty."
}

variable "enable_tenancy_wide_policy" {
  type        = bool
  default     = true
  description = "Grant control-plane dynamic group tenancy-wide orchestration rights."
}

variable "create_apigw" {
  default     = false
  description = "Create API Gateway resources."
}

variable "create_waf" {
  default     = false
  description = "Create WAF resources."
}

# ---------------------------------------------------------------------------
# Legacy Container Instance Variables (kept for backwards compatibility)
# ---------------------------------------------------------------------------

variable "ci_shape" {
  default     = "CI.Standard.Ampere.Generic"
  description = "DEPRECATED: Container Instance shape. Use vm_shape instead."
}

variable "ci_ocpus" {
  default     = 1
  description = "DEPRECATED: Container Instance OCPUs. Use vm_ocpus instead."
}

variable "ci_memory_gbs" {
  default     = 4
  description = "DEPRECATED: Container Instance memory. Use vm_memory_gbs instead."
}
