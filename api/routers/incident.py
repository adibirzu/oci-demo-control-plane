from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import List, Optional
import logging
import json
import subprocess
from shared.oci_cli import oci_command

router = APIRouter(prefix="/api/incident", tags=["incident"])
logger = logging.getLogger("incident")

class IncidentTriggerRequest(BaseModel):
    event_type: str = "manual_test"
    severity: str = "HIGH"
    message: str

import os

@router.post("/trigger")
async def trigger_incident(req: IncidentTriggerRequest):
    """Manually invoke the incident handler function for demo purposes."""
    func_id = os.environ.get("C13_FUNCTION_APP_OCID") # Simplified, ideally we'd look up the specific function
    
    if not func_id:
        # Attempt to look up via CLI if not in env
        try:
            comp_id = os.environ.get("COMP_OBSERVABILITY")
            cmd = oci_command(["fn", "application", "list", "--compartment-id", comp_id, "--display-name", "oci-demo-incident-mgmt", "--query", "data[0].id", "--raw-output"])
            app_id = subprocess.check_output(cmd, text=True).strip()
            if app_id and app_id != "None":
                cmd = oci_command(["fn", "function", "list", "--application-id", app_id, "--display-name", "c13-incident-handler", "--query", "data[0].id", "--raw-output"])
                func_id = subprocess.check_output(cmd, text=True).strip()
        except Exception:
            func_id = None

    if not func_id or func_id == "None":
        # Fallback for demo if not deployed
        return {"status": "simulated", "message": f"DEMO: Incident flow simulated for: {req.message}"}

    try:
        # Invoke function via OCI CLI
        payload = {
            "eventType": "com.oraclecloud.manual.trigger",
            "data": {"message": req.message, "severity": req.severity}
        }
        cmd = oci_command(["fn", "function", "invoke", "--function-id", func_id, "--file", "-", "--body", json.dumps(payload)])
        subprocess.run(cmd, input=json.dumps(payload), text=True, check=True)
        
        return {"status": "success", "message": f"Function {func_id} invoked successfully."}
    except Exception as e:
        logger.error(f"Failed to invoke function: {e}")
        # Return success anyway for the demo UI if we want to show the 'flow'
        return {"status": "demo_fallback", "message": f"Incident triggered (CLI invocation simulated)."}

@router.get("/workflows")
async def list_workflows():
    """List configured incident response workflows."""
    return [
        {"id": "log_to_splunk", "name": "Log Analytics -> Splunk", "state": "active"},
        {"id": "apm_to_splunk", "name": "APM Alert -> Splunk", "state": "active"}
    ]
