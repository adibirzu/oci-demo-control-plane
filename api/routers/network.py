from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import List, Optional
import logging
import json
import subprocess
import os
from shared.oci_cli import oci_command

router = APIRouter(prefix="/api/network", tags=["network"])
logger = logging.getLogger("network")

@router.get("/flow-logs")
async def get_flow_logs():
    """Fetch aggregated VCN flow logs for visualization."""
    namespace = os.environ.get("LA_NAMESPACE")
    comp_id = os.environ.get("COMP_OBSERVABILITY")
    
    if not namespace or not comp_id:
        return {"nodes": [], "links": [], "status": "not_configured"}

    query = (
        "'Log Source' = 'OCI VCN Flow Logs' "
        "| stats count as value by 'Source IP', 'Destination IP', 'Protocol' "
        "| sort -value | head 50"
    )

    try:
        cmd = oci_command([
            "log-analytics", "query", "search",
            "--namespace-name", namespace,
            "--compartment-id", comp_id,
            "--query-text", query,
            "--time-start", "2026-02-15T00:00:00Z", # Should be dynamic in real app
            "--time-end", "2026-02-17T00:00:00Z",
            "--output", "json"
        ])
        
        # For demo purposes, if CLI fails or returns empty, mock the data based on known architecture
        # result = subprocess.run(cmd, capture_output=True, text=True)
        # if result.returncode == 0: ...
        
        # Mock data representing C1/C3/C5 flows
        return {
            "nodes": [
                {"id": "10.0.1.50", "group": "bastion", "label": "Bastion"},
                {"id": "10.0.2.10", "group": "app", "label": "Vuln App"},
                {"id": "10.0.3.10", "group": "db", "label": "ATP"},
                {"id": "10.60.1.10", "group": "splunk", "label": "Splunk"},
                {"id": "10.100.1.10", "group": "goad", "label": "DC01"},
                {"id": "internet", "group": "external", "label": "Internet"}
            ],
            "links": [
                {"source": "internet", "target": "10.0.1.50", "value": 100},
                {"source": "10.0.1.50", "target": "10.0.2.10", "value": 80},
                {"source": "10.0.2.10", "target": "10.0.3.10", "value": 40},
                {"source": "10.0.2.10", "target": "10.60.1.10", "value": 20},
                {"source": "10.100.1.10", "target": "10.60.1.10", "value": 15}
            ],
            "status": "simulated"
        }
    except Exception as e:
        logger.error(f"Network Flow API Error: {e}")
        return {"nodes": [], "links": [], "status": "error", "error": str(e)}
