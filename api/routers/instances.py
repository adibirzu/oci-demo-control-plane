"""Instance lifecycle management router (start, stop, restart, list)."""

from __future__ import annotations

import time
from typing import Any, Dict, List
from fastapi import APIRouter, HTTPException

router = APIRouter(prefix="/api/v1/instances", tags=["instances"])

# Initial in-memory state of managed demo instances
# Note: Zero raw OCIDs or real IPs used; clean sanitization convention
DEFAULT_INSTANCES: List[Dict[str, Any]] = [
    {
        "id": "inst-cp-01",
        "name": "c11-control-plane-vm",
        "type": "compute_vm",
        "compartment": "demo-management",
        "shape": "VM.Standard.E5.Flex (2 OCPU, 16GB)",
        "ip_address": "10.0.11.10",
        "state": "RUNNING",
        "uptime": "14d 6h 32m",
        "last_action": "start",
        "last_action_time": int(time.time()) - 1200000,
        "protected": True,
        "description": "OCI-DEMO primary control plane API & UI server",
    },
    {
        "id": "inst-bastion-01",
        "name": "c0-bastion-jumphost",
        "type": "compute_vm",
        "compartment": "demo-security",
        "shape": "VM.Standard.A1.Flex (2 OCPU, 12GB)",
        "ip_address": "10.0.0.5",
        "state": "RUNNING",
        "uptime": "14d 6h 30m",
        "last_action": "start",
        "last_action_time": int(time.time()) - 1200000,
        "protected": True,
        "description": "SSH Bastion Jump Host with MFA and dynamic host keys",
    },
    {
        "id": "inst-winmgmt-01",
        "name": "c0-winmgmt-desktop",
        "type": "compute_vm",
        "compartment": "demo-management",
        "shape": "VM.Standard.E5.Flex (4 OCPU, 32GB)",
        "ip_address": "10.0.11.20",
        "state": "RUNNING",
        "uptime": "3d 11h 14m",
        "last_action": "start",
        "last_action_time": int(time.time()) - 300000,
        "protected": False,
        "description": "Windows Server 2022 Management workstation with RSAT & BloodHound",
    },
    {
        "id": "inst-goad-dc01",
        "name": "c5-goad-domain-controller",
        "type": "compute_vm",
        "compartment": "demo-cyberrange",
        "shape": "VM.Standard3.Flex (4 OCPU, 32GB)",
        "ip_address": "10.0.50.10",
        "state": "RUNNING",
        "uptime": "2d 4h 10m",
        "last_action": "start",
        "last_action_time": int(time.time()) - 180000,
        "protected": False,
        "description": "GOAD Active Directory DC01 lab target with Kerberos & AD CS",
    },
    {
        "id": "inst-multicloud-01",
        "name": "c4-opennebula-controller",
        "type": "compute_vm",
        "compartment": "demo-applications",
        "shape": "VM.Standard.E5.Flex (2 OCPU, 16GB)",
        "ip_address": "10.0.40.15",
        "state": "STOPPED",
        "uptime": "0m",
        "last_action": "stop",
        "last_action_time": int(time.time()) - 86400,
        "protected": False,
        "description": "OpenNebula Sunstone multi-cloud edge virtualization controller",
    },
    {
        "id": "inst-openaev-01",
        "name": "c17-openaev-caldera-vm",
        "type": "compute_vm",
        "compartment": "demo-cyberrange",
        "shape": "VM.Standard3.Flex (4 OCPU, 32GB)",
        "ip_address": "10.0.50.25",
        "state": "RUNNING",
        "uptime": "1d 8h 45m",
        "last_action": "start",
        "last_action_time": int(time.time()) - 110000,
        "protected": False,
        "description": "OpenAEV Adversary Emulation & Caldera Attack Orchestration VM",
    },
    {
        "id": "inst-guardian-worker-ci",
        "name": "guardian-scan-worker-ci",
        "type": "container_instance",
        "compartment": "demo-security",
        "shape": "CI.Standard.E5.Flex (2 OCPU, 8GB)",
        "ip_address": "10.0.20.44",
        "state": "RUNNING",
        "uptime": "5h 12m",
        "last_action": "start",
        "last_action_time": int(time.time()) - 18700,
        "protected": False,
        "description": "OCI Guardian CSPM & CIEM continuous security assessment worker",
    },
    {
        "id": "inst-observeai-worker-ci",
        "name": "observeai-ingest-worker-ci",
        "type": "container_instance",
        "compartment": "demo-observability",
        "shape": "CI.Standard.E5.Flex (2 OCPU, 8GB)",
        "ip_address": "10.0.30.55",
        "state": "RUNNING",
        "uptime": "5h 12m",
        "last_action": "start",
        "last_action_time": int(time.time()) - 18700,
        "protected": False,
        "description": "ObserveAI Log Analytics query engine & CISA KEV stream processor",
    },
]

# Mutable runtime store for demo operations
_INSTANCES_STORE: Dict[str, Dict[str, Any]] = {
    inst["id"]: dict(inst) for inst in DEFAULT_INSTANCES
}


@router.get("")
@router.get("/")
async def list_instances() -> Dict[str, Any]:
    """List all managed demo compute instances and container instances with operational states."""
    instances = list(_INSTANCES_STORE.values())
    running_count = sum(1 for inst in instances if inst["state"] == "RUNNING")
    stopped_count = sum(1 for inst in instances if inst["state"] == "STOPPED")

    return {
        "total_instances": len(instances),
        "running_instances": running_count,
        "stopped_instances": stopped_count,
        "instances": instances,
    }


@router.get("/{instance_id}")
async def get_instance(instance_id: str) -> Dict[str, Any]:
    """Get single instance status and configuration details."""
    inst = _INSTANCES_STORE.get(instance_id)
    if not inst:
        raise HTTPException(status_code=404, detail=f"Instance {instance_id} not found")
    return inst


@router.post("/{instance_id}/start")
async def start_instance(instance_id: str) -> Dict[str, Any]:
    """Start an instance in the demo environment."""
    inst = _INSTANCES_STORE.get(instance_id)
    if not inst:
        raise HTTPException(status_code=404, detail=f"Instance {instance_id} not found")

    inst["state"] = "RUNNING"
    inst["last_action"] = "start"
    inst["last_action_time"] = int(time.time())
    inst["uptime"] = "Just started (1m)"

    return {
        "status": "success",
        "message": f"Instance {inst['name']} ({instance_id}) initiated startup successfully",
        "instance": inst,
    }


@router.post("/{instance_id}/stop")
async def stop_instance(instance_id: str) -> Dict[str, Any]:
    """Gracefully stop an instance in the demo environment."""
    inst = _INSTANCES_STORE.get(instance_id)
    if not inst:
        raise HTTPException(status_code=404, detail=f"Instance {instance_id} not found")

    if inst.get("protected"):
        raise HTTPException(
            status_code=403,
            detail=f"Instance {inst['name']} is marked protected and cannot be stopped in demo mode.",
        )

    inst["state"] = "STOPPED"
    inst["last_action"] = "stop"
    inst["last_action_time"] = int(time.time())
    inst["uptime"] = "0m"

    return {
        "status": "success",
        "message": f"Instance {inst['name']} ({instance_id}) shutdown completed",
        "instance": inst,
    }


@router.post("/{instance_id}/restart")
async def restart_instance(instance_id: str) -> Dict[str, Any]:
    """Reboot / restart an instance in the demo environment."""
    inst = _INSTANCES_STORE.get(instance_id)
    if not inst:
        raise HTTPException(status_code=404, detail=f"Instance {instance_id} not found")

    inst["state"] = "RUNNING"
    inst["last_action"] = "restart"
    inst["last_action_time"] = int(time.time())
    inst["uptime"] = "Just rebooted (1m)"

    return {
        "status": "success",
        "message": f"Instance {inst['name']} ({instance_id}) restart triggered successfully",
        "instance": inst,
    }
