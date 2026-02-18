output "vm_public_ip" {
  value       = oci_core_instance.control_plane.public_ip
  description = "Public IP of the control plane VM"
}

output "vm_ocid" {
  value       = oci_core_instance.control_plane.id
  description = "OCID of the control plane VM"
}

output "control_plane_dynamic_group_ocid" {
  value       = oci_identity_dynamic_group.control_plane.id
  description = "Dynamic group OCID used by the control-plane instance principal"
}

output "control_plane_policy_ocid" {
  value       = oci_identity_policy.control_plane_policy.id
  description = "IAM policy OCID used by the control-plane dynamic group"
}

output "control_plane_url" {
  value = var.create_apigw ? "https://${oci_apigateway_gateway.this[0].hostname}/control/" : "http://${oci_core_instance.control_plane.public_ip}:8000"
}

output "ssh_command" {
  value       = "ssh opc@${oci_core_instance.control_plane.public_ip}"
  description = "SSH command to connect to the control plane VM"
}

output "cloud_init_log_command" {
  value       = "ssh opc@${oci_core_instance.control_plane.public_ip} 'sudo tail -50 /var/log/cloud-init-output.log'"
  description = "Command to check cloud-init progress"
}
