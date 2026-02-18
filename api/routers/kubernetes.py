from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import List, Optional
import logging
import json
import subprocess
import os
from shared.oci_cli import oci_command

router = APIRouter(prefix="/api/kubernetes", tags=["kubernetes"])
logger = logging.getLogger("kubernetes")

@router.get("/status")
async def get_cluster_status():
    """Get OKE Cluster status."""
    cluster_id = os.environ.get("OCI_OKE_CLUSTER_OCID")
    if not cluster_id:
        return {"status": "not_configured"}
    
    try:
        cmd = oci_command(["ce", "cluster", "get", "--cluster-id", cluster_id, "--query", 'data."lifecycle-state"', "--raw-output"])
        status = subprocess.check_output(cmd, text=True).strip()
        return {
            "status": status,
            "cluster_id": cluster_id,
            "name": os.environ.get("OCI_OKE_CLUSTER_NAME", "oke-quickstart")
        }
    except Exception as e:
        logger.error(f"Cluster status error: {e}")
        return {"status": "error", "message": str(e)}

@router.get("/mesh")
async def get_mesh_status():
    """Get Istio Service Mesh status."""
    if os.environ.get("C8_ISTIO_INSTALLED") != "true":
        return {"installed": False, "version": "N/A", "status": "Not Installed"}

    try:
        # Check for Istio pods
        # Requires kubectl configured in the environment or run via OCI Cloud Shell logic
        # For the Control Plane VM, we assume kubectl is set up for the cluster
        cmd = ["kubectl", "get", "pods", "-n", "istio-system", "-o", "json"]
        result = subprocess.run(cmd, capture_output=True, text=True)
        
        if result.returncode != 0:
             return {"installed": True, "status": "Unreachable (Check kubectl)"}

        pods = json.loads(result.stdout)
        running = [p for p in pods.get('items', []) if p['status']['phase'] == 'Running']
        
        return {
            "installed": True,
            "version": "1.20.2", # Static for demo
            "status": "Healthy" if len(running) > 0 else "Degraded",
            "pods_running": len(running),
            "total_pods": len(pods.get('items', []))
        }
    except Exception as e:
        logger.error(f"Mesh status error: {e}")
        # Return installed but unknown if check fails
        return {"installed": True, "status": "Unknown", "error": str(e)}
