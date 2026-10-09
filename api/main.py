"""Standalone, OKE-oriented OCI-DEMO control-plane runtime."""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from api.menu_registry import DEFAULT_COMPONENTS, build_menu
from api.routers import c7_security_jobs, cluster, deployments, instances


ROOT_DIR = Path(__file__).resolve().parent.parent
UI_DIR = ROOT_DIR / "ui"
RUNTIME = "oke"
VERSION = "3.2.0"

app = FastAPI(title="OCI-DEMO OKE Control Plane", version=VERSION)
app.include_router(c7_security_jobs.router)
app.include_router(deployments.router)
app.include_router(instances.router)
app.include_router(cluster.router)
app.mount("/static", StaticFiles(directory=UI_DIR), name="static")


def component_snapshot() -> list[dict[str, str]]:
    """Return a new snapshot; runtime configuration never mutates module state."""
    enabled = frozenset(
        value.strip()
        for value in os.getenv("CONTROL_PLANE_ENABLED_COMPONENTS", "c8").split(",")
        if value.strip()
    )
    return [
        {
            "id": component["id"],
            "label": component["label"],
            "status": "deployed" if component["id"] in enabled else component["status"],
        }
        for component in DEFAULT_COMPONENTS
    ]


@app.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "runtime": RUNTIME, "version": VERSION}


@app.get("/api/components")
async def components() -> dict[str, list[dict[str, str]]]:
    return {"components": component_snapshot()}


@app.get("/api/menus")
async def menus() -> dict[str, list[dict[str, object]]]:
    return {"menus": build_menu(component_snapshot())}


@app.get("/api/demo/menus")
async def demo_menus() -> list[dict[str, object]]:
    """Compatibility alias for the legacy single-file UI."""
    return build_menu(component_snapshot())


@app.api_route("/api/security-tools/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
async def disabled_security_tool_proxy(path: str) -> None:
    """Keep legacy generic tool routes fail-closed."""
    raise HTTPException(status_code=404, detail="Generic security-tool proxying is disabled")


@app.api_route("/api/attacks/tools/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
async def disabled_attack_tool_proxy(path: str) -> None:
    """Keep legacy generic tool routes fail-closed."""
    raise HTTPException(status_code=404, detail="Generic security-tool proxying is disabled")


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(UI_DIR / "index.html")
