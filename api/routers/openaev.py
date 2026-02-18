import json
import logging
import os
from typing import Optional

from fastapi import APIRouter, HTTPException

router = APIRouter(prefix="/api/openaev", tags=["openaev"])
logger = logging.getLogger("openaev")


def _openaev_url() -> str:
    """Return the configured OpenAEV base URL, or empty string."""
    return os.environ.get("C17_OPENAEV_URL", "").rstrip("/")


def _openaev_token() -> str:
    """Return the OpenAEV admin token."""
    return os.environ.get("C17_OPENAEV_ADMIN_TOKEN", "")


def _openaev_request(path: str, method: str = "GET", data: dict = None, timeout: int = 10):
    """Make a request to the OpenAEV API."""
    import urllib.request
    base = _openaev_url()
    url = f"{base}{path}"
    body = json.dumps(data).encode() if data else None
    req = urllib.request.Request(
        url, method=method, data=body,
        headers={
            "Authorization": f"Bearer {_openaev_token()}",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode())


@router.get("/health")
async def openaev_health():
    """Check connectivity to the OpenAEV API."""
    base = _openaev_url()
    if not base:
        return {"status": "not_configured", "url": None}
    try:
        body = _openaev_request("/api/health")
        return {"status": "connected", "url": base, "openaev": body}
    except Exception as exc:
        return {"status": "unreachable", "url": base, "error": str(exc)}


@router.get("/scenarios")
async def openaev_scenarios():
    """List simulation scenarios from OpenAEV."""
    base = _openaev_url()
    if not base:
        return {"scenarios": [], "status": "not_configured"}
    try:
        scenarios = _openaev_request("/api/scenarios")
        return {"scenarios": scenarios, "count": len(scenarios) if isinstance(scenarios, list) else 0, "status": "ok"}
    except Exception as exc:
        return {"scenarios": [], "count": 0, "status": "error", "error": str(exc)}


@router.get("/injectors")
async def openaev_injectors():
    """List injectors (verify Caldera registration)."""
    base = _openaev_url()
    if not base:
        return {"injectors": [], "status": "not_configured"}
    try:
        injectors = _openaev_request("/api/injectors")
        return {"injectors": injectors, "count": len(injectors) if isinstance(injectors, list) else 0, "status": "ok"}
    except Exception as exc:
        return {"injectors": [], "count": 0, "status": "error", "error": str(exc)}


@router.get("/exercises")
async def openaev_exercises():
    """List exercises from OpenAEV."""
    base = _openaev_url()
    if not base:
        return {"exercises": [], "status": "not_configured"}
    try:
        exercises = _openaev_request("/api/exercises")
        return {"exercises": exercises, "count": len(exercises) if isinstance(exercises, list) else 0, "status": "ok"}
    except Exception as exc:
        return {"exercises": [], "count": 0, "status": "error", "error": str(exc)}


@router.api_route("/{path:path}", methods=["GET", "POST"])
async def openaev_proxy(path: str):
    """Generic passthrough proxy to the OpenAEV API.

    Routes ``/api/openaev/<anything>`` -> ``C17_OPENAEV_URL/<anything>``.
    """
    base = _openaev_url()
    if not base:
        raise HTTPException(status_code=503, detail="C17_OPENAEV_URL not configured")

    import urllib.request
    target = f"{base}/{path}"
    try:
        req = urllib.request.Request(
            target, method="GET",
            headers={"Authorization": f"Bearer {_openaev_token()}"},
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            body = json.loads(resp.read().decode())
        return body
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"OpenAEV proxy error: {exc}")
