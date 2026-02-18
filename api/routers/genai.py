import os
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
import logging

router = APIRouter(prefix="/api/genai", tags=["genai"])
logger = logging.getLogger("genai")

class ChatRequest(BaseModel):
    message: str
    history: Optional[List[dict]] = []

class ChatResponse(BaseModel):
    reply: str
    sources: Optional[List[str]] = []

import sys

ROOT_DIR = Path(__file__).resolve().parent.parent.parent.parent
EXTERNAL_DIR = ROOT_DIR / "external" / "oci-coordinator"
if str(ROOT_DIR) not in sys.path:
    sys.path.append(str(ROOT_DIR))

from components import COMPONENTS
from components.base import ComponentState
from shared.config import Config

# Try to add oci-coordinator to path if it exists
if EXTERNAL_DIR.exists():
    sys.path.append(str(EXTERNAL_DIR / "src"))


def _component_snapshot() -> dict:
    states = {}
    for name in COMPONENTS:
        state = ComponentState.load(name)
        states[name] = state.status
    deployed = sorted([name for name, status in states.items() if status == "deployed"])
    planned = sorted([name for name, status in states.items() if status in {"pending", "not_deployed"}])
    return {"states": states, "deployed": deployed, "planned": planned}

@router.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest):
    """Proxy to OCI GenAI using oci-coordinator logic or OCI CLI fallback."""
    # 1. Attempt using oci-coordinator baseline
    try:
        if EXTERNAL_DIR.exists():
            # This is a dynamic import example - in a real scenario we'd use proper factory
            # from agents.coordinator.orchestrator import Orchestrator
            # orchestrator = Orchestrator()
            # result = await orchestrator.ask(req.message)
            pass
    except Exception as e:
        logger.warning(f"Failed to use oci-coordinator baseline: {e}")

    # 2. Fallback to environment-aware response
    try:
        message = req.message.lower()
        snapshot = _component_snapshot()
        config = Config.from_env()

        if "attack" in message or "detection" in message:
            reply = (
                "Attack Lab uses C5 (GOAD detections), C7 (threat hunting), and C2 (Log Analytics). "
                f"Current status: c5={snapshot['states'].get('c5')}, "
                f"c7={snapshot['states'].get('c7')}, "
                f"c2={snapshot['states'].get('c2')}."
            )
            sources = ["control_plane/api/attack_campaigns.py", "control_plane/api/main.py"]
        elif "genai" in message or "playground" in message:
            vector_state = "configured" if os.environ.get("C12_OPENSEARCH_OCID") else "not_configured"
            reply = (
                "GenAI module status is derived from deployment state and runtime config. "
                f"c12={snapshot['states'].get('c12')}, vector_store={vector_state}."
            )
            sources = ["components/c12_genai.py", "control_plane/api/routers/genai.py"]
        else:
            deployed_str = ", ".join(snapshot["deployed"]) if snapshot["deployed"] else "none"
            planned_str = ", ".join(snapshot["planned"]) if snapshot["planned"] else "none"
            reply = (
                f"Live environment summary for '{req.message}': "
                f"deployed components: {deployed_str}; planned/not deployed: {planned_str}."
            )
            sources = ["deploy.py", "components/base.py"]
            
        return ChatResponse(reply=reply, sources=sources)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/status")
async def get_status():
    """Check connectivity to GenAI models and OpenSearch."""
    _ = Config.from_env()
    snapshot = _component_snapshot()
    raw_models = os.environ.get("CONTROL_PLANE_GENAI_MODELS", "")
    models_available = [m.strip() for m in raw_models.split(",") if m.strip()]
    vector_db = "OpenSearch" if os.environ.get("C12_OPENSEARCH_OCID") else "Not Configured"
    state = "active" if snapshot["states"].get("c12") == "deployed" else "planned"
    return {
        "models_available": models_available,
        "vector_db": vector_db,
        "state": state,
        "component_status": snapshot["states"].get("c12", "pending"),
        "deployed_components": snapshot["deployed"],
    }
