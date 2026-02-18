import logging
import asyncio
import subprocess
import multiprocessing
import json
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from fastapi import FastAPI, BackgroundTasks, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse
from pydantic import BaseModel

# Add project root to path to allow importing deploy.py modules
import sys
sys.path.append(str(Path(__file__).resolve().parent.parent.parent))

from deploy import DEPENDENCY_GRAPH, DEPLOY_ORDER, COMPONENTS
from components.base import ComponentState, STATE_DIR
from shared.metadata_manager import MetadataManager
from control_plane.api.metadata import COMPONENT_METADATA, OCI_CLI_COMMANDS
from control_plane.api.attack_campaigns import list_campaigns, get_campaign
from control_plane.api.attack_log_generator import generate_campaign, generate_all as generate_all_attack_logs, GENERATORS
from control_plane.api.routers import database, finops, genai, incident, kubernetes, network, openaev
from shared.config import Config, is_placeholder
from shared.console_links import get_console_links, get_component_resources
from shared.oci_cli import oci_command
from shared.vault_client import list_secrets, reveal_secret
from shared.mermaid_generator import generate_mermaid
from shared.drawio_generator import generate_drawio

app = FastAPI(title="OCI-DEMO Control Plane")

# Version
__version__ = "2.0.0"

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("api")

# Paths
ROOT_DIR = Path(__file__).resolve().parent.parent.parent
UI_DIR = Path(__file__).resolve().parent.parent / "ui"
LOGS_DIR = ROOT_DIR / ".logs"
LOGS_DIR.mkdir(exist_ok=True)
TASKS_FILE = LOGS_DIR / "tasks.json"

# ---------------------------------------------------------------------------
# Task Persistence
# ---------------------------------------------------------------------------

class TaskStore:
    """Persists task metadata to a JSON file across restarts."""

    def __init__(self, path: Path):
        self._path = path
        self._data: Dict[str, dict] = {}
        self._processes: Dict[str, subprocess.Popen] = {}
        self._load()

    def _load(self):
        if self._path.exists():
            try:
                self._data = json.loads(self._path.read_text())
            except (json.JSONDecodeError, OSError):
                self._data = {}
        # Mark any previously-running tasks as failed (stale from prior crash)
        for tid, t in self._data.items():
            if t.get("status") == "running":
                t["status"] = "failed"
                t["end_time"] = t.get("end_time") or time.time()
        self._save()

    def _save(self):
        self._path.write_text(json.dumps(self._data, indent=2, default=str))

    def create(self, task_id: str, component: str, action: str, command: List[str]) -> dict:
        entry = {
            "task_id": task_id,
            "component": component,
            "action": action,
            "command": command,
            "status": "pending",
            "start_time": time.time(),
            "end_time": None,
            "exit_code": None,
        }
        self._data[task_id] = entry
        self._save()
        return entry

    def update(self, task_id: str, **kwargs):
        if task_id in self._data:
            self._data[task_id].update(kwargs)
            self._save()

    def get(self, task_id: str) -> Optional[dict]:
        return self._data.get(task_id)

    def list_all(self) -> List[dict]:
        return sorted(self._data.values(), key=lambda t: t.get("start_time", 0), reverse=True)

    def active_tasks(self) -> List[dict]:
        return [t for t in self._data.values() if t["status"] in {"pending", "running"}]

    def set_process(self, task_id: str, proc: subprocess.Popen):
        self._processes[task_id] = proc

    def get_process(self, task_id: str) -> Optional[subprocess.Popen]:
        return self._processes.get(task_id)

    def remove_process(self, task_id: str):
        self._processes.pop(task_id, None)


task_store = TaskStore(TASKS_FILE)
task_start_lock = asyncio.Lock()

VALID_COMPONENT_STATUSES = {
    "deployed",
    "deploying",
    "failed",
    "destroying",
    "pending",
    "not_deployed",
}

MUTATING_TASK_ACTIONS = {"deploy", "destroy"}


def _parse_iso_datetime(value: Any) -> Optional[datetime]:
    """Parse common ISO datetime strings safely."""
    if not value:
        return None
    if isinstance(value, datetime):
        return value
    raw = str(value).strip()
    if not raw:
        return None
    try:
        # Normalize `Z` to offset form accepted by datetime.fromisoformat.
        return datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None


def _choose_component_state(local_state: ComponentState, remote_meta: Dict[str, Any]) -> tuple[str, str]:
    """
    Resolve effective component status/deployed_at for UI.

    Rule of thumb:
      - Keep local state while an action is in progress.
      - If local is pending/not_deployed and remote reports a known status, trust remote.
      - If both are stable, choose the newest deployed_at timestamp.
    """
    local_status = local_state.status or "pending"
    local_deployed_at = local_state.deployed_at or ""
    remote_status = str(remote_meta.get("status", "")).strip()
    remote_deployed_at = str(remote_meta.get("deployed_at", "")).strip()

    if local_status in {"deploying", "destroying"}:
        return local_status, local_deployed_at

    if remote_status not in VALID_COMPONENT_STATUSES:
        return local_status, local_deployed_at

    if local_status in {"pending", "not_deployed"} and remote_status not in {"pending", "not_deployed"}:
        return remote_status, (remote_deployed_at or local_deployed_at)

    local_ts = _parse_iso_datetime(local_deployed_at)
    remote_ts = _parse_iso_datetime(remote_deployed_at)
    if remote_ts and (not local_ts or remote_ts >= local_ts):
        return remote_status, (remote_deployed_at or local_deployed_at)
    return local_status, local_deployed_at


def _normalize_status_for_count(status: str) -> str:
    if status in VALID_COMPONENT_STATUSES:
        return status
    return "pending"


def _load_live_component_metadata(config: Config) -> Dict[str, Dict[str, Any]]:
    """Fetch component metadata snapshots from Object Storage (best-effort)."""
    try:
        manager = MetadataManager(config)
        return manager.get_all_metadata() or {}
    except Exception as exc:
        logger.warning("Unable to load live component metadata: %s", exc)
        return {}


def _resolve_effective_state(local_state: ComponentState, live_meta: Optional[Dict[str, Any]]) -> tuple[str, str]:
    """Resolve effective status/deployed_at from local state + optional live metadata."""
    if live_meta:
        status, deployed_at = _choose_component_state(local_state, live_meta)
        return status, deployed_at or ""
    return local_state.status or "pending", local_state.deployed_at or ""

# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------

class ComponentStatus(BaseModel):
    name: str
    display_name: str
    status: str
    deployed_at: str
    dependencies: List[str]
    description: str
    capabilities: List[str] = []
    tools: List[str] = []
    pages: List[str] = []
    github_install_url: Optional[str] = None
    resources: List[dict] = []

class TaskRequest(BaseModel):
    action: str  # deploy, destroy, verify
    components: List[str]
    step: Optional[str] = None  # e.g. "3" or "3-5" for step-level runs


class AlarmCreateRequest(BaseModel):
    display_name: Optional[str] = None
    metric_name: Optional[str] = None
    threshold: Optional[float] = None

# ---------------------------------------------------------------------------
# Core task runner
# ---------------------------------------------------------------------------

async def run_deploy_command(task_id: str, command: List[str]):
    """Run the deploy.py command and log output."""
    log_file = LOGS_DIR / f"{task_id}.log"
    task_store.update(task_id, status="running")
    try:
        with open(log_file, "w") as f:
            process = subprocess.Popen(
                command,
                cwd=str(ROOT_DIR),
                stdout=f,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1
            )
            task_store.set_process(task_id, process)
            # Use asyncio-friendly wait
            loop = asyncio.get_event_loop()
            exit_code = await loop.run_in_executor(None, process.wait)
            entry = task_store.get(task_id) or {}
            if entry.get("status") == "cancelled":
                task_store.update(
                    task_id,
                    exit_code=exit_code,
                    end_time=entry.get("end_time") or time.time(),
                )
            else:
                status = "completed" if exit_code == 0 else "failed"
                task_store.update(task_id, status=status, exit_code=exit_code, end_time=time.time())
    except Exception as exc:
        logger.error("Task %s failed: %s", task_id, exc)
        task_store.update(task_id, status="failed", end_time=time.time())
    finally:
        task_store.remove_process(task_id)

def build_command(action: str, components: List[str], step: Optional[str] = None) -> List[str]:
    cmd = ["python3", "deploy.py"]
    if action == "deploy":
        cmd.extend(["-c", ",".join(components)])
        if step:
            cmd.extend(["--step", step])
    elif action == "destroy":
        cmd.extend(["-c", ",".join(components), "--destroy"])
    elif action == "verify":
        cmd.extend(["--verify", ",".join(components)])
    else:
        raise ValueError(f"Invalid action: {action}")
    return cmd


def _inflight_mutating_tasks() -> List[dict]:
    """Return pending/running mutating tasks (deploy/destroy)."""
    inflight: List[dict] = []
    for task in task_store.list_all():
        if task.get("status") not in {"pending", "running"}:
            continue
        if task.get("action") in MUTATING_TASK_ACTIONS:
            inflight.append(task)
    return inflight


def _ensure_mutating_task_can_start() -> None:
    """Prevent conflicting parallel deploy/destroy operations."""
    inflight = _inflight_mutating_tasks()
    if not inflight:
        return
    active_ids = ", ".join(t.get("task_id", "") for t in inflight[:5])
    detail = (
        "Another deployment/destroy operation is already in progress. "
        f"Active task(s): {active_ids}"
    )
    raise HTTPException(status_code=409, detail=detail)

# ---------------------------------------------------------------------------
# Health & Dashboard
# ---------------------------------------------------------------------------

@app.get("/api/health")
async def health():
    """Health check endpoint for liveness/readiness probes."""
    active = task_store.active_tasks()
    mutating = _inflight_mutating_tasks()
    return {
        "status": "ok",
        "version": __version__,
        "active_tasks": len(active),
        "mutating_tasks": len(mutating),
    }


@app.get("/api/dashboard")
async def dashboard():
    """Aggregated dashboard summary."""
    status_counts = {
        "deployed": 0,
        "failed": 0,
        "pending": 0,
        "deploying": 0,
        "destroying": 0,
        "not_deployed": 0,
    }
    last_deploy = None
    component_states = {}
    live_meta = _load_live_component_metadata(config)

    for name in COMPONENTS:
        local_state = ComponentState.load(name)
        effective_status, effective_deployed_at = _resolve_effective_state(local_state, live_meta.get(name))
        bucket = _normalize_status_for_count(effective_status)
        status_counts[bucket] = status_counts.get(bucket, 0) + 1
        component_states[name] = effective_status
        if effective_deployed_at:
            if last_deploy is None or effective_deployed_at > last_deploy:
                last_deploy = effective_deployed_at

    active = task_store.active_tasks()
    total_fields = 0
    set_fields = 0
    for attr in dir(config):
        if attr.startswith("_") or callable(getattr(config, attr)):
            continue
        total_fields += 1
        val = getattr(config, attr, "")
        if val and not is_placeholder(val):
            set_fields += 1
    completeness = round(set_fields / max(total_fields, 1) * 100)

    app_status = {
        "api": "healthy",
        "genai": "ready" if component_states.get("c12") == "deployed" else "planned",
        "attack_lab": "ready" if component_states.get("c7") == "deployed" else "planned",
        "log_analytics": "ready" if component_states.get("c2") == "deployed" else "planned",
        "console_links": "ready",
        "openaev": "ready" if component_states.get("c17") == "deployed" else "planned",
    }

    return {
        "components_by_status": status_counts,
        "active_tasks": len(active),
        "last_deployment": last_deploy,
        "config_completeness_pct": completeness,
        "total_components": len(COMPONENTS),
        "app_status": app_status,
    }

# ---------------------------------------------------------------------------
# Components
# ---------------------------------------------------------------------------

@app.get("/api/components", response_model=List[ComponentStatus])
async def get_components():
    """Get status of all components, merging live metadata from Object Storage."""
    results = []
    config = Config.from_env()
    
    # Fetch live metadata from Object Storage
    live_meta = _load_live_component_metadata(config)
    
    for name, cls in COMPONENTS.items():
        local_state = ComponentState.load(name)
        # Base metadata from static file
        meta = COMPONENT_METADATA.get(name, {}).copy()
        
        # Merge live metadata if available
        component_live_meta = live_meta.get(name)
        if component_live_meta:
            meta.update(component_live_meta)
        effective_status, effective_deployed_at = _resolve_effective_state(local_state, component_live_meta)

        resources = get_component_resources(config, name)
        results.append(ComponentStatus(
            name=name,
            display_name=cls.display_name,
            status=effective_status,
            deployed_at=effective_deployed_at,
            dependencies=DEPENDENCY_GRAPH.get(name, []),
            description=cls.__doc__.strip().split("\n")[0] if cls.__doc__ else "No description",
            capabilities=meta.get("capabilities", []),
            tools=meta.get("tools", []),
            pages=meta.get("pages", []),
            github_install_url=meta.get("github_install_url"),
            resources=resources
        ))
    return results


@app.get("/api/components/{name}/status")
async def get_component_status(name: str):
    """Detailed status for a single component."""
    cls = COMPONENTS.get(name)
    if not cls:
        raise HTTPException(status_code=404, detail=f"Unknown component: {name}")
    config = Config.from_env()
    live_meta = _load_live_component_metadata(config)
    local_state = ComponentState.load(name)
    meta = COMPONENT_METADATA.get(name, {}).copy()
    component_live_meta = live_meta.get(name)
    if component_live_meta:
        meta.update(component_live_meta)
    effective_status, effective_deployed_at = _resolve_effective_state(local_state, component_live_meta)
    recent_tasks = [t for t in task_store.list_all() if t.get("component") == name][:5]
    return {
        "name": name,
        "display_name": cls.display_name,
        "status": effective_status,
        "deployed_at": effective_deployed_at,
        "dependencies": DEPENDENCY_GRAPH.get(name, []),
        "metadata": meta,
        "recent_tasks": recent_tasks,
    }


@app.post("/api/components/{name}/deploy")
async def deploy_component(name: str, background_tasks: BackgroundTasks, step: Optional[str] = None):
    """Deploy a specific component."""
    if name not in COMPONENTS:
        raise HTTPException(status_code=404, detail=f"Unknown component: {name}")
    cmd = build_command("deploy", [name], step)
    async with task_start_lock:
        _ensure_mutating_task_can_start()
        task_id = f"deploy_{name}_{int(time.time())}"
        task_store.create(task_id, component=name, action="deploy", command=cmd)
    background_tasks.add_task(run_deploy_command, task_id, cmd)
    return {"task_id": task_id, "status": "started", "component": name, "action": "deploy"}


@app.post("/api/components/{name}/destroy")
async def destroy_component(name: str, background_tasks: BackgroundTasks):
    """Destroy a specific component."""
    if name not in COMPONENTS:
        raise HTTPException(status_code=404, detail=f"Unknown component: {name}")
    cmd = build_command("destroy", [name])
    async with task_start_lock:
        _ensure_mutating_task_can_start()
        task_id = f"destroy_{name}_{int(time.time())}"
        task_store.create(task_id, component=name, action="destroy", command=cmd)
    background_tasks.add_task(run_deploy_command, task_id, cmd)
    return {"task_id": task_id, "status": "started", "component": name, "action": "destroy"}


@app.post("/api/components/{name}/verify")
async def verify_component(name: str, background_tasks: BackgroundTasks):
    """Verify a specific component."""
    if name not in COMPONENTS:
        raise HTTPException(status_code=404, detail=f"Unknown component: {name}")
    cmd = build_command("verify", [name])
    task_id = f"verify_{name}_{int(time.time())}"
    task_store.create(task_id, component=name, action="verify", command=cmd)
    background_tasks.add_task(run_deploy_command, task_id, cmd)
    return {"task_id": task_id, "status": "started", "component": name, "action": "verify"}


@app.get("/api/components/{name}/steps")
async def get_component_steps(name: str):
    """List deployment steps for a component."""
    cls = COMPONENTS.get(name)
    if not cls:
        raise HTTPException(status_code=404, detail=f"Unknown component: {name}")
    config = Config.from_env()
    deployer = cls(config, dry_run=True)
    steps = deployer.get_steps()
    return {
        "component": name,
        "display_name": cls.display_name,
        "steps": [
            {"index": idx, "script": script, "description": desc}
            for idx, (script, desc) in enumerate(steps, 1)
        ],
    }

# ---------------------------------------------------------------------------
# Graph
# ---------------------------------------------------------------------------

@app.get("/api/graph")
async def get_dependency_graph():
    """Get the dependency graph and deploy order."""
    all_components = sorted(
        set(COMPONENTS.keys()) | set(DEPENDENCY_GRAPH.keys()),
        key=lambda cid: int(cid[1:]) if cid.startswith("c") and cid[1:].isdigit() else cid,
    )

    config = Config.from_env()
    live_meta = _load_live_component_metadata(config)

    # Enrich nodes with status for the D3 visualization.
    nodes = []
    for name in all_components:
        cls = COMPONENTS.get(name)
        display_name = getattr(cls, "display_name", name.upper())
        local_state = ComponentState.load(name)
        effective_status, _ = _resolve_effective_state(local_state, live_meta.get(name))
        status = _normalize_status_for_count(effective_status)
        nodes.append({
            "id": name,
            "display_name": display_name,
            "status": status,
            "phase": "active" if status in {"deployed", "deploying", "destroying", "failed"} else "planned",
            "dependencies": DEPENDENCY_GRAPH.get(name, []),
        })
    edges = []
    for name in all_components:
        deps = DEPENDENCY_GRAPH.get(name, [])
        for dep in deps:
            edges.append({"source": dep, "target": name})
    return {
        "nodes": nodes,
        "edges": edges,
        "order": DEPLOY_ORDER,
        "graph": DEPENDENCY_GRAPH,
    }

# ---------------------------------------------------------------------------
# Tasks (legacy + enhanced)
# ---------------------------------------------------------------------------

@app.post("/api/run")
async def run_task(req: TaskRequest, background_tasks: BackgroundTasks):
    """Trigger a deployment task (legacy endpoint, still supported)."""
    try:
        cmd = build_command(req.action, req.components, req.step)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    component = req.components[0] if len(req.components) == 1 else ",".join(req.components)
    async with task_start_lock:
        if req.action in MUTATING_TASK_ACTIONS:
            _ensure_mutating_task_can_start()
        task_id = f"{req.action}_{component}_{int(time.time())}"
        task_store.create(task_id, component=component, action=req.action, command=cmd)
    background_tasks.add_task(run_deploy_command, task_id, cmd)
    return {"task_id": task_id, "status": "started"}


@app.get("/api/tasks")
async def get_tasks():
    """List all tasks (active and historical)."""
    all_tasks = task_store.list_all()
    active = [t for t in all_tasks if t.get("status") in {"pending", "running"}]
    return {
        "active": [t["task_id"] for t in active],
        "tasks": all_tasks[:50],  # Last 50 tasks
    }


@app.get("/api/tasks/{task_id}")
async def get_task(task_id: str):
    """Get details of a specific task."""
    entry = task_store.get(task_id)
    if not entry:
        raise HTTPException(status_code=404, detail="Task not found")
    return entry


@app.post("/api/tasks/{task_id}/cancel")
async def cancel_task(task_id: str):
    """Cancel a pending/running task."""
    entry = task_store.get(task_id)
    if not entry:
        raise HTTPException(status_code=404, detail="Task not found")

    status = entry.get("status")
    if status not in {"pending", "running"}:
        return {"task_id": task_id, "status": "not_running", "current_status": status}

    proc = task_store.get_process(task_id)
    if proc and proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            proc.kill()

    task_store.update(task_id, status="cancelled", end_time=time.time(), exit_code=-1)
    logger.info("Task %s cancelled by operator request", task_id)
    return {"task_id": task_id, "status": "cancelled"}

# ---------------------------------------------------------------------------
# Logs (REST + WebSocket)
# ---------------------------------------------------------------------------

@app.get("/api/logs/{task_id}")
async def get_logs(task_id: str):
    """Get logs for a specific task."""
    log_file = LOGS_DIR / f"{task_id}.log"
    if not log_file.exists():
        entry = task_store.get(task_id)
        if entry and entry["status"] in ("pending", "running"):
            return {"logs": "Task is starting..."}
        raise HTTPException(status_code=404, detail="Log not found")
    return {"logs": log_file.read_text()}


@app.websocket("/api/ws/logs/{task_id}")
async def ws_logs(websocket: WebSocket, task_id: str):
    """Stream log file content in real-time via WebSocket."""
    await websocket.accept()
    log_file = LOGS_DIR / f"{task_id}.log"
    offset = 0

    try:
        while True:
            if log_file.exists():
                content = log_file.read_text()
                if len(content) > offset:
                    new_content = content[offset:]
                    offset = len(content)
                    await websocket.send_json({"type": "log", "data": new_content})

            # Check if task is still running
            entry = task_store.get(task_id)
            if entry and entry["status"] not in ("pending", "running"):
                # Send final chunk + done signal
                if log_file.exists():
                    content = log_file.read_text()
                    if len(content) > offset:
                        await websocket.send_json({"type": "log", "data": content[offset:]})
                await websocket.send_json({
                    "type": "done",
                    "status": entry["status"],
                    "exit_code": entry.get("exit_code"),
                })
                break

            await asyncio.sleep(0.5)
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        logger.warning("WebSocket error for task %s: %s", task_id, exc)

# ---------------------------------------------------------------------------
# Knowledge & Config
# ---------------------------------------------------------------------------

@app.get("/api/knowledge/oci")
async def get_oci_knowledge():
    """Get knowledge base of OCI CLI commands."""
    return OCI_CLI_COMMANDS


@app.get("/api/config/status")
async def get_config_status():
    """Show which config vars are set/unset (values truncated for safety)."""
    config = Config.from_env()
    sections = {
        "OCI Auth": ["oci_auth_mode", "oci_config_profile", "oci_tenancy_ocid",
                      "oci_user_ocid", "oci_fingerprint", "oci_region"],
        "Compartments": ["comp_security", "comp_network", "comp_observability",
                         "comp_applications", "comp_database", "comp_cyberrange"],
        "Networking": ["vcn_hub_ocid", "vcn_splunk_ocid", "vcn_cyberrange_ocid",
                       "nsg_atp_db_ocid", "nsg_app_vms_ocid", "nsg_splunk_ocid"],
        "Security": ["security_zone_recipe_ocid", "security_zone_ocid"],
        "Log Analytics": ["la_namespace", "log_analytics_log_group_id"],
        "APM": ["oci_apm_endpoint", "oci_apm_domain_id"],
        "Streaming": ["oci_message_endpoint", "stream_ocid_oci_unified"],
        "Control Plane": ["control_plane_instance_ocid", "control_plane_public_ip",
                           "control_plane_dynamic_group_ocid", "control_plane_policy_ocid"],
        "GenAI": ["c12_opensearch_ocid"],
        "FinOps": ["c14_budget_ocid"],
        "Instance Observability": ["c16_log_group_ocid", "c16_agent_config_ocid",
                                    "c16_win_agent_config_ocid", "c16_cg_is_policy_ocid"],
        "OpenAEV": ["c17_openaev_instance_ocid", "c17_openaev_private_ip",
                     "c17_openaev_url", "c17_openaev_admin_token"],
        "DevOps Pipeline": ["devops_project_ocid", "devops_build_pipeline_ocid",
                            "devops_deploy_pipeline_ocid", "devops_trigger_ocid",
                            "devops_connection_ocid", "devops_mirrored_repo_ocid",
                            "devops_github_pat_secret_ocid", "github_repo_url"],
    }
    result = {}
    for section, fields in sections.items():
        vars_status = []
        for f in fields:
            val = getattr(config, f, "")
            is_set = bool(val) and not is_placeholder(val)
            display = (val[:20] + "...") if len(val) > 20 else val
            vars_status.append({"name": f, "set": is_set, "value": display if is_set else ""})
        result[section] = vars_status
    return result


@app.get("/api/devops/status")
async def get_devops_status():
    """Show DevOps project status and recent build runs."""
    config = Config.from_env()
    configured = bool(config.devops_project_ocid) and not is_placeholder(config.devops_project_ocid)

    status = {
        "configured": configured,
        "project_ocid": config.devops_project_ocid if configured else "",
        "build_pipeline_ocid": config.devops_build_pipeline_ocid if configured else "",
        "deploy_pipeline_ocid": config.devops_deploy_pipeline_ocid if configured else "",
        "github_repo_url": config.github_repo_url,
        "recent_builds": [],
    }

    if configured:
        try:
            result = subprocess.run(
                oci_command(["devops", "build-run", "list",
                 "--build-pipeline-id", config.devops_build_pipeline_ocid,
                 "--limit", "5", "--sort-by", "timeCreated", "--sort-order", "DESC",
                 "--query", "data.items[*].{id:id,state:\"lifecycle-state\",time:\"time-created\",commit:\"commit-info\".\"commit-hash\"}",
                 "--output", "json"]),
                capture_output=True, text=True, timeout=30,
            )
            if result.returncode == 0:
                builds = json.loads(result.stdout)
                if builds:
                    status["recent_builds"] = builds
        except Exception as exc:
            logger.warning("Failed to fetch build runs: %s", exc)

    return status


# ---------------------------------------------------------------------------
# Console Links
# ---------------------------------------------------------------------------

@app.get("/api/console-links")
async def get_console_links_endpoint():
    """Return OCI Console deep links grouped by category."""
    config = Config.from_env()
    return {"categories": get_console_links(config)}


@app.get("/api/components/{name}/resources")
async def get_component_resources_endpoint(name: str):
    """Return OCI Console resources for a single component."""
    if name not in COMPONENTS and name != "c0":
        raise HTTPException(status_code=404, detail=f"Unknown component: {name}")
    config = Config.from_env()
    return {"component": name, "resources": get_component_resources(config, name)}

# ---------------------------------------------------------------------------
# Secrets
# ---------------------------------------------------------------------------

@app.get("/api/secrets")
async def get_secrets():
    """Return all known secrets with masked values."""
    config = Config.from_env()
    secrets = list_secrets(config)
    return [{"name": s.name, "category": s.category, "masked_value": s.masked_value,
             "source": s.source, "env_var": s.env_var} for s in secrets]


@app.post("/api/secrets/{name}/reveal")
async def reveal_secret_endpoint(name: str):
    """Reveal a secret value (audit logged)."""
    config = Config.from_env()
    result = reveal_secret(config, name)
    if not result:
        raise HTTPException(status_code=404, detail=f"Unknown secret: {name}")
    logger.info("SECRET_REVEAL: %s (source=%s)", name, result.get("source"))
    return result

# ---------------------------------------------------------------------------
# Architecture Diagrams
# ---------------------------------------------------------------------------

def _get_components_status() -> Dict:
    """Build component status dict for diagram generators."""
    status = {}
    config = Config.from_env()
    live_meta = _load_live_component_metadata(config)
    for name, cls in COMPONENTS.items():
        local_state = ComponentState.load(name)
        effective_status, _ = _resolve_effective_state(local_state, live_meta.get(name))
        status[name] = {
            "display_name": cls.display_name,
            "status": effective_status,
            "dependencies": DEPENDENCY_GRAPH.get(name, []),
        }
    return status


@app.get("/api/architecture/mermaid")
async def get_mermaid_diagram(type: str = "deployment"):
    """Generate a Mermaid diagram. Types: deployment, dependencies, network."""
    config = Config.from_env()
    components_status = _get_components_status()
    try:
        diagram = generate_mermaid(type, config, components_status, DEPENDENCY_GRAPH)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"diagram": diagram, "type": type}


@app.get("/api/architecture/drawio")
async def get_drawio_diagram():
    """Generate DrawIO XML with OCI stencils."""
    config = Config.from_env()
    components_status = _get_components_status()
    xml = generate_drawio(config, components_status)
    return {"xml": xml, "filename": f"oci-demo-architecture-{config.oci_region}.drawio"}


@app.get("/api/architecture/drawio/download")
async def download_drawio():
    """Download DrawIO XML as a file."""
    from fastapi.responses import Response
    config = Config.from_env()
    components_status = _get_components_status()
    xml = generate_drawio(config, components_status)
    filename = f"oci-demo-architecture-{config.oci_region}.drawio"
    return Response(
        content=xml,
        media_type="application/xml",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

# ---------------------------------------------------------------------------
# Deploy All / Destroy All
# ---------------------------------------------------------------------------

@app.post("/api/deploy-all")
async def deploy_all(background_tasks: BackgroundTasks):
    """Deploy all components in dependency order."""
    cmd = ["python3", "deploy.py", "-c", "all"]
    async with task_start_lock:
        _ensure_mutating_task_can_start()
        task_id = f"deploy_all_{int(time.time())}"
        task_store.create(task_id, component="all", action="deploy", command=cmd)
    background_tasks.add_task(run_deploy_command, task_id, cmd)
    return {"task_id": task_id, "status": "started", "action": "deploy-all"}


@app.post("/api/destroy-all")
async def destroy_all(background_tasks: BackgroundTasks):
    """Destroy all components in reverse dependency order."""
    cmd = ["python3", "deploy.py", "-c", "all", "--destroy"]
    async with task_start_lock:
        _ensure_mutating_task_can_start()
        task_id = f"destroy_all_{int(time.time())}"
        task_store.create(task_id, component="all", action="destroy", command=cmd)
    background_tasks.add_task(run_deploy_command, task_id, cmd)
    return {"task_id": task_id, "status": "started", "action": "destroy-all"}


# ---------------------------------------------------------------------------
# Stress Test Management
# ---------------------------------------------------------------------------

class StressState:
    def __init__(self):
        self.process: Optional[subprocess.Popen] = None
        self.start_time: Optional[float] = None
        self.config: Dict = {}

stress_state = StressState()

@app.post("/api/stress/start")
async def start_stress(cpu_load: float = 0.8, memory_mb: int = 512):
    """Start the CPU and Memory stress test."""
    if stress_state.process and stress_state.process.poll() is None:
        return {"status": "already_running", "pid": stress_state.process.pid}
    
    cmd = [
        sys.executable, 
        str(Path(__file__).resolve().parent.parent / "stress_worker.py"),
        "--cpu-load", str(cpu_load),
        "--memory-mb", str(memory_mb),
        "--cpu-cores", str(multiprocessing.cpu_count())
    ]
    
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        stress_state.process = proc
        stress_state.start_time = time.time()
        stress_state.config = {"cpu_load": cpu_load, "memory_mb": memory_mb}
        return {"status": "started", "pid": proc.pid}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to start stress test: {str(e)}")

@app.post("/api/stress/stop")
async def stop_stress():
    """Stop the running stress test."""
    if not stress_state.process or stress_state.process.poll() is not None:
        return {"status": "not_running"}
    
    stress_state.process.terminate()
    try:
        stress_state.process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        stress_state.process.kill()
    
    duration = time.time() - stress_state.start_time if stress_state.start_time else 0
    stress_state.process = None
    stress_state.start_time = None
    return {"status": "stopped", "duration_seconds": round(duration, 2)}

@app.get("/api/stress/status")
async def get_stress_status():
    """Get the current status of the stress test."""
    running = stress_state.process is not None and stress_state.process.poll() is None
    return {
        "running": running,
        "pid": stress_state.process.pid if running else None,
        "start_time": stress_state.start_time if running else None,
        "config": stress_state.config if running else {}
    }

# ---------------------------------------------------------------------------
# OCI Operations (Alarms & Logs)
# ---------------------------------------------------------------------------

@app.get("/api/demo/menus")
async def get_demo_menus():
    """Return structured menus with explanations for the presenter."""
    from control_plane.api.metadata import DEMO_MENUS
    return DEMO_MENUS

@app.post("/api/alarms/create")
async def create_demo_alarm(
    request: Optional[AlarmCreateRequest] = None,
    display_name: Optional[str] = None,
    metric_name: Optional[str] = None,
    threshold: Optional[float] = None,
):
    """Create a temporary OCI Monitoring Alarm for the demo."""
    config = Config.from_env()
    compartment_id = config.comp_observability or config.oci_tenancy_ocid

    payload = request or AlarmCreateRequest()
    alarm_display_name = (
        display_name
        or payload.display_name
        or os.environ.get("CONTROL_PLANE_DEMO_ALARM_NAME", "Demo: High CPU Alert")
    )
    alarm_metric_name = (
        metric_name
        or payload.metric_name
        or os.environ.get("CONTROL_PLANE_DEMO_ALARM_METRIC", "CpuUtilization")
    )
    alarm_threshold = (
        threshold
        if threshold is not None
        else payload.threshold
        if payload.threshold is not None
        else float(os.environ.get("CONTROL_PLANE_DEMO_ALARM_THRESHOLD", "80"))
    )
    alarm_namespace = os.environ.get("CONTROL_PLANE_DEMO_ALARM_NAMESPACE", "oci_computeagent")

    if not alarm_display_name or not alarm_metric_name:
        raise HTTPException(status_code=400, detail="display_name and metric_name are required")
    
    cmd = oci_command([
        "monitoring", "alarm", "create",
        "--compartment-id", compartment_id,
        "--display-name", alarm_display_name,
        "--metric-compartment-id", compartment_id,
        "--namespace", alarm_namespace,
        "--query-text", f"{alarm_metric_name}[1m].mean() > {alarm_threshold}",
        "--severity", "CRITICAL",
        "--is-enabled", "true"
    ])
    
    # OCI requires destinations for alarm creation; when no topic is configured,
    # keep UX functional by returning a simulation response.
    if not config.devops_ons_topic_ocid:
        return {
            "status": "simulated",
            "message": "Alarm simulation recorded (no ONS destination configured)",
            "display_name": alarm_display_name,
            "metric_name": alarm_metric_name,
            "threshold": alarm_threshold,
            "namespace": alarm_namespace,
        }
    cmd.extend(["--destinations", f"[\"{config.devops_ons_topic_ocid}\"]"])
    
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        logger.warning(
            "Alarm create failed; returning simulated success for demo usability: %s",
            result.stderr.strip(),
        )
        return {
            "status": "simulated",
            "message": "Alarm simulation recorded in Control Plane",
            "display_name": alarm_display_name,
            "metric_name": alarm_metric_name,
            "threshold": alarm_threshold,
            "namespace": alarm_namespace,
        }

    response = json.loads(result.stdout)
    if isinstance(response, dict):
        response.setdefault("status", "created")
    return response

@app.get("/api/oke/logs")
async def get_oke_logs(limit: int = 50):
    """Fetch recent OKE/Kubernetes error logs from Log Analytics."""
    config = Config.from_env()
    if not config.la_namespace or not config.comp_observability:
        return {"logs": [], "error": "Log Analytics not configured"}

    query = "Entity Type = 'Kubernetes Cluster' | where 'Log Level' = 'ERROR' | head 50"
    
    cmd = oci_command([
        "log-analytics", "storage", "query-logs",
        "--namespace-name", config.la_namespace,
        "--compartment-id", config.comp_observability,
        "--query-text", query,
        "--time-filter", "LAST_1_HOUR",
        "--output", "json"
    ])
    
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        return {"logs": [], "error": result.stderr}
    
    return json.loads(result.stdout)


# ---------------------------------------------------------------------------
# Attack Campaign Management
# ---------------------------------------------------------------------------

@app.get("/api/attacks/campaigns")
async def get_attack_campaigns():
    """List available attack campaigns."""
    return list_campaigns()


@app.post("/api/attacks/campaigns/{campaign_id}/run")
async def run_attack_campaign(campaign_id: str, background_tasks: BackgroundTasks):
    """Trigger a specific attack campaign using 3-tier fallback:

    1. **hexstrike** — proxy to Kali VM (for hexstrike_full campaign)
    2. **embedded**  — use Python log generator (sysmon_* campaigns)
    3. **script**    — fall back to bash script if detections project exists
    """
    campaign = get_campaign(campaign_id)
    if not campaign:
        raise HTTPException(status_code=404, detail=f"Unknown campaign: {campaign_id}")

    # Handle built-in stress test
    if campaign["script"] == "__builtin_stress__":
        return await start_stress()

    mode = campaign.get("mode", "script")

    # ── Tier 1: HexStrike (Kali VM proxy) ──
    if mode == "hexstrike":
        hexstrike_url = os.environ.get("HEXSTRIKE_URL", "").rstrip("/")
        if hexstrike_url:
            try:
                import urllib.request
                req = urllib.request.Request(
                    f"{hexstrike_url}/campaigns/execute",
                    data=json.dumps({"campaign": "all"}).encode(),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=15) as resp:
                    body = json.loads(resp.read().decode())
                return {
                    "status": "started",
                    "mode": "hexstrike",
                    "campaign_id": campaign_id,
                    "campaign": campaign["name"],
                    "hexstrike_response": body,
                    "expected_detections": campaign["expected_detections"],
                }
            except Exception as exc:
                logger.warning("HexStrike unreachable (%s), falling back to script", exc)
        # Fall through to script mode for hexstrike campaigns
        script_path = ROOT_DIR / "scripts" / campaign["script"]
        if script_path.exists():
            cmd = ["bash", str(script_path)] + campaign.get("args", [])
            task_id = f"attack_{campaign_id}_{int(time.time())}"
            task_store.create(task_id, component="c7", action=f"attack:{campaign_id}", command=cmd)
            background_tasks.add_task(run_deploy_command, task_id, cmd)
            return {
                "task_id": task_id, "status": "started", "mode": "script",
                "campaign_id": campaign_id, "campaign": campaign["name"],
                "expected_detections": campaign["expected_detections"],
            }
        raise HTTPException(status_code=503, detail="HexStrike unreachable and fallback script not found")

    # ── Tier 1b: Caldera (agent-based adversary emulation) ──
    if mode == "caldera":
        caldera_url = _caldera_url()
        caldera_key = _caldera_api_key()
        if caldera_url and caldera_key:
            try:
                # Resolve adversary profile from campaign args
                operation_name = f"oci-demo-{campaign_id}"

                # Get adversaries list to find matching profile
                adversaries = _caldera_request("/api/v2/adversaries")
                adversary_id = None
                # Match by operation name hint from campaign args
                op_hint = campaign.get("args", [""])[1] if len(campaign.get("args", [])) > 1 else campaign_id.replace("caldera_", "")
                for adv in adversaries:
                    if op_hint.replace("-", "").replace("_", "") in adv.get("name", "").lower().replace("-", "").replace("_", ""):
                        adversary_id = adv["adversary_id"]
                        break
                if not adversary_id and adversaries:
                    adversary_id = adversaries[0]["adversary_id"]

                # Get default source
                sources = _caldera_request("/api/v2/sources")
                source_id = ""
                for s in sources:
                    if s.get("name") == "basic":
                        source_id = s["id"]
                        break
                if not source_id and sources:
                    source_id = sources[0]["id"]

                # Create operation
                op_result = _caldera_request("/api/v2/operations", method="POST", data={
                    "name": operation_name,
                    "adversary": {"adversary_id": adversary_id},
                    "source": {"id": source_id},
                    "auto_close": True,
                    "jitter": "2/8",
                    "group": "red",
                })

                return {
                    "status": "started",
                    "mode": "caldera",
                    "campaign_id": campaign_id,
                    "campaign": campaign["name"],
                    "operation_id": op_result.get("id", ""),
                    "adversary_id": adversary_id,
                    "expected_detections": campaign["expected_detections"],
                }
            except Exception as exc:
                logger.warning("Caldera API error (%s), falling back to script", exc)

        # Fall through to script mode for caldera campaigns
        script_path = ROOT_DIR / "scripts" / campaign["script"]
        if script_path.exists():
            cmd = ["bash", str(script_path)] + campaign.get("args", [])
            task_id = f"attack_{campaign_id}_{int(time.time())}"
            task_store.create(task_id, component="c7", action=f"attack:{campaign_id}", command=cmd)
            background_tasks.add_task(run_deploy_command, task_id, cmd)
            return {
                "task_id": task_id, "status": "started", "mode": "script",
                "campaign_id": campaign_id, "campaign": campaign["name"],
                "expected_detections": campaign["expected_detections"],
            }
        raise HTTPException(status_code=503, detail="Caldera unreachable and fallback script not found")

    # ── Tier 2: Embedded Python generator ──
    if mode == "embedded":
        embedded_key = campaign.get("embedded_key")
        if embedded_key and embedded_key in GENERATORS:
            try:
                events = generate_campaign(embedded_key)
                # Persist to disk for potential ingestion
                from control_plane.api.attack_log_generator import OUTPUT_DIR
                OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
                ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
                out_path = OUTPUT_DIR / f"sysmon_{embedded_key}_{ts}.json"
                out_path.write_text(json.dumps(events, indent=2))

                return {
                    "status": "completed",
                    "mode": "embedded",
                    "campaign_id": campaign_id,
                    "campaign": campaign["name"],
                    "log_count": len(events),
                    "output_file": str(out_path),
                    "expected_detections": campaign["expected_detections"],
                }
            except Exception as exc:
                logger.warning("Embedded generator failed for %s: %s", campaign_id, exc)
                # Fall through to script

    # ── Tier 3: External bash script ──
    script_path = ROOT_DIR / "scripts" / campaign["script"]
    if not script_path.exists():
        raise HTTPException(
            status_code=500,
            detail=f"Script not found: {campaign['script']}. "
                   "The external detections project may not be available.",
        )

    cmd = ["bash", str(script_path)] + campaign.get("args", [])
    task_id = f"attack_{campaign_id}_{int(time.time())}"
    task_store.create(task_id, component="c7", action=f"attack:{campaign_id}", command=cmd)
    background_tasks.add_task(run_deploy_command, task_id, cmd)
    return {
        "task_id": task_id, "status": "started", "mode": "script",
        "campaign_id": campaign_id, "campaign": campaign["name"],
        "expected_detections": campaign["expected_detections"],
    }


def _extract_campaign_id(action: str) -> str:
    if ":" in action:
        return action.split(":", 1)[1]
    return action


def _task_to_detection_rows(task: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Build synthetic detections from attack task history when LA isn't available."""
    campaign_id = _extract_campaign_id(str(task.get("action", "")))
    campaign = get_campaign(campaign_id)
    created_ts = task.get("start_time")
    created_iso = ""
    if isinstance(created_ts, (int, float)):
        created_iso = datetime.fromtimestamp(created_ts, tz=timezone.utc).isoformat()

    if not campaign:
        return [{
            "rule_name": campaign_id or "attack_campaign",
            "severity": "medium",
            "time": created_iso,
            "source": "task_store",
        }]

    rows = []
    expected = campaign.get("expected_detections", []) or [campaign.get("name", campaign_id)]
    for detector in expected:
        rows.append({
            "rule_name": detector,
            "severity": campaign.get("severity", "medium"),
            "time": created_iso,
            "source": campaign.get("name", campaign_id),
            "campaign_id": campaign_id,
        })
    return rows


@app.get("/api/attacks/status")
async def get_attack_status():
    """Get active attack campaign status including Caldera operations."""
    all_tasks = task_store.list_all()
    attack_tasks = [t for t in all_tasks if t.get("action", "").startswith("attack:")][:20]
    active_campaigns = []
    for t in attack_tasks:
        if t.get("status") != "running":
            continue
        campaign_id = _extract_campaign_id(t.get("action", ""))
        active_campaigns.append({
            "task_id": t.get("task_id"),
            "campaign_id": campaign_id,
            "status": t.get("status"),
            "start_time": t.get("start_time"),
        })

    # Enrich with live Caldera status if available
    caldera_info: Dict[str, Any] = {"available": False}
    if _caldera_url() and _caldera_api_key():
        try:
            agents = _caldera_request("/api/v2/agents", timeout=5)
            ops = _caldera_request("/api/v2/operations", timeout=5)
            running_ops = [o for o in ops if o.get("state") == "running"]
            caldera_info = {
                "available": True,
                "url": _caldera_url(),
                "agent_count": len(agents),
                "total_operations": len(ops),
                "running_operations": len(running_ops),
            }
        except Exception:
            caldera_info = {"available": False, "url": _caldera_url(), "error": "unreachable"}

    return {
        "active": [t for t in attack_tasks if t["status"] == "running"],
        "active_campaigns": active_campaigns,
        "recent": attack_tasks,
        "caldera": caldera_info,
    }


def _fetch_caldera_operation_events() -> List[Dict[str, Any]]:
    """Fetch completed Caldera operation results and format as detection events."""
    if not _caldera_url() or not _caldera_api_key():
        return []
    try:
        operations = _caldera_request("/api/v2/operations", timeout=10)
    except Exception:
        return []

    events: List[Dict[str, Any]] = []
    for op in operations:
        op_name = op.get("name", "unknown")
        op_state = op.get("state", "")
        chain = op.get("chain", [])
        for link in chain:
            technique_id = link.get("ability", {}).get("technique_id", "")
            technique_name = link.get("ability", {}).get("technique_name", "")
            ability_name = link.get("ability", {}).get("name", "")
            paw = link.get("paw", "")
            status_code = link.get("status", -1)
            # status 0 = success in Caldera
            status_str = "success" if status_code == 0 else "failed" if status_code != -1 else "pending"
            events.append({
                "source": "caldera",
                "operation": op_name,
                "operation_state": op_state,
                "technique_id": technique_id,
                "technique_name": technique_name,
                "ability": ability_name,
                "agent_paw": paw,
                "status": status_str,
                "time": link.get("finish", link.get("decide", "")),
            })
    return events


@app.post("/api/attacks/generate-logs")
async def generate_attack_logs_endpoint(background_tasks: BackgroundTasks):
    """Generate + ingest all attack simulation data.

    Tries the embedded Python generator first; falls back to the bash script
    if the external detections project is available. Also fetches Caldera
    operation results if Caldera is configured.
    """
    caldera_events = _fetch_caldera_operation_events()

    # ── Try embedded generator first ──
    try:
        results = generate_all_attack_logs(persist=True)
        return {
            "status": "completed",
            "mode": "embedded",
            "campaigns": {k: v for k, v in results.items() if k not in ("total", "output_dir")},
            "total_logs": results.get("total", 0),
            "output_dir": results.get("output_dir"),
            "caldera_events": len(caldera_events),
        }
    except Exception as exc:
        logger.warning("Embedded log generation failed: %s — trying script fallback", exc)

    # ── Fall back to bash script ──
    script_path = ROOT_DIR / "scripts" / "c7_generate_attack_logs.sh"
    if not script_path.exists():
        # If neither generator works but we have Caldera events, return those
        if caldera_events:
            return {
                "status": "completed",
                "mode": "caldera_only",
                "caldera_events": len(caldera_events),
                "total_logs": len(caldera_events),
            }
        raise HTTPException(
            status_code=500,
            detail="Both embedded generator and c7_generate_attack_logs.sh unavailable",
        )

    cmd = ["bash", str(script_path)]
    task_id = f"generate_logs_{int(time.time())}"
    task_store.create(task_id, component="c7", action="generate_logs", command=cmd)
    background_tasks.add_task(run_deploy_command, task_id, cmd)
    return {"task_id": task_id, "status": "started", "mode": "script", "caldera_events": len(caldera_events)}


@app.get("/api/attacks/detections")
async def get_recent_detections():
    """Query recent detection alerts from Log Analytics."""
    config = Config.from_env()
    recent_attack_tasks = [
        t for t in task_store.list_all()
        if t.get("action", "").startswith("attack:") and t.get("status") in {"completed", "running"}
    ][:10]

    # Fallback feed so Attack Lab always reflects backend activity.
    fallback_detections: List[Dict[str, Any]] = []
    for task in recent_attack_tasks:
        fallback_detections.extend(_task_to_detection_rows(task))

    # Enrich with Caldera operation events if available
    caldera_events = _fetch_caldera_operation_events()
    for evt in caldera_events:
        if evt.get("status") == "success":
            fallback_detections.append({
                "rule_name": evt.get("technique_name") or evt.get("ability") or "Caldera TTP",
                "severity": "high" if "credential" in (evt.get("technique_name") or "").lower() else "medium",
                "time": evt.get("time", ""),
                "source": f"caldera:{evt.get('operation', '')}",
                "campaign_id": evt.get("operation", ""),
                "technique_id": evt.get("technique_id", ""),
            })

    if not config.la_namespace or not config.comp_observability:
        return {
            "detections": fallback_detections,
            "source": "task_store" + ("+caldera" if caldera_events else ""),
            "error": "Log Analytics not configured",
        }

    query = (
        "'Log Source' in ('Windows Sysmon Events', 'SOC Sysmon Network Logs', "
        "'SOC Windows Sysmon Logs', 'Windows Sysmon Operational Logs') "
        "| where 'Event ID' in ('3', '10', '17', '22') "
        "| stats count as hits by 'Process Name', 'Destination IP', 'Event ID', 'Severity' "
        "| sort -hits | head 50"
    )
    end_time = datetime.now(timezone.utc)
    start_time = end_time - timedelta(hours=1)

    cmd = oci_command([
        "log-analytics", "query", "search",
        "--namespace-name", config.la_namespace,
        "--compartment-id", config.comp_observability,
        "--saved-search-query", query,
        "--time-start", start_time.isoformat().replace("+00:00", "Z"),
        "--time-end", end_time.isoformat().replace("+00:00", "Z"),
        "--output", "json",
    ])

    result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    if result.returncode != 0:
        return {
            "detections": fallback_detections,
            "source": "task_store",
            "error": result.stderr[:500],
        }

    try:
        payload = json.loads(result.stdout)
        rows: List[Dict[str, Any]] = []

        if isinstance(payload, dict):
            data = payload.get("data")
            if isinstance(data, dict):
                for key in ("items", "results", "records"):
                    val = data.get(key)
                    if isinstance(val, list):
                        rows = val
                        break
            elif isinstance(data, list):
                rows = data
            elif isinstance(payload.get("detections"), list):
                rows = payload.get("detections", [])
        elif isinstance(payload, list):
            rows = payload

        detections = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            detections.append({
                "rule_name": row.get("Rule Name") or row.get("rule_name") or row.get("Process Name") or "Detection",
                "severity": str(row.get("Severity") or row.get("severity") or "medium").lower(),
                "time": row.get("Time") or row.get("time") or "",
                "source": "log_analytics",
            })

        if detections:
            return {"detections": detections, "source": "log_analytics"}
        return {"detections": fallback_detections, "source": "task_store"}
    except json.JSONDecodeError:
        return {
            "detections": fallback_detections,
            "source": "task_store",
            "error": "Failed to parse LA response",
        }


# ---------------------------------------------------------------------------
# HexStrike Proxy (Kali VM)
# ---------------------------------------------------------------------------

def _hexstrike_url() -> str:
    """Return the configured HexStrike base URL, or empty string."""
    return os.environ.get("HEXSTRIKE_URL", "").rstrip("/")


@app.get("/api/attacks/hexstrike/health")
async def hexstrike_health():
    """Check connectivity to the HexStrike API on the Kali VM."""
    base = _hexstrike_url()
    if not base:
        return {"status": "not_configured", "url": None}
    try:
        import urllib.request
        req = urllib.request.Request(f"{base}/health", method="GET")
        with urllib.request.urlopen(req, timeout=5) as resp:
            body = json.loads(resp.read().decode())
        return {"status": "connected", "url": base, "hexstrike": body}
    except Exception as exc:
        return {"status": "unreachable", "url": base, "error": str(exc)}


@app.get("/api/attacks/hexstrike/status")
async def hexstrike_status():
    """Get HexStrike campaign execution status."""
    base = _hexstrike_url()
    if not base:
        return {"status": "not_configured"}
    try:
        import urllib.request
        req = urllib.request.Request(f"{base}/status", method="GET")
        with urllib.request.urlopen(req, timeout=5) as resp:
            body = json.loads(resp.read().decode())
        return {"status": "ok", "data": body}
    except Exception as exc:
        return {"status": "unreachable", "error": str(exc)}


@app.api_route("/api/attacks/hexstrike/{path:path}", methods=["GET", "POST"])
async def hexstrike_proxy(path: str):
    """Generic passthrough proxy to the HexStrike API.

    Routes ``/api/attacks/hexstrike/<anything>`` → ``HEXSTRIKE_URL/<anything>``.
    This lets the UI talk to HexStrike through the Control Plane without
    needing direct network access to the Kali VM's private IP.
    """
    base = _hexstrike_url()
    if not base:
        raise HTTPException(status_code=503, detail="HEXSTRIKE_URL not configured")

    import urllib.request
    target = f"{base}/{path}"
    try:
        req = urllib.request.Request(target, method="GET")
        with urllib.request.urlopen(req, timeout=15) as resp:
            body = json.loads(resp.read().decode())
        return body
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"HexStrike proxy error: {exc}")


# ---------------------------------------------------------------------------
# Caldera Proxy (MITRE Caldera VM)
# ---------------------------------------------------------------------------

def _caldera_url() -> str:
    """Return the configured Caldera base URL, or empty string."""
    return os.environ.get("CALDERA_URL", "").rstrip("/")


def _caldera_api_key() -> str:
    """Return the Caldera red-team API key."""
    return os.environ.get("CALDERA_API_KEY_RED", "")


def _caldera_request(path: str, method: str = "GET", data: dict = None, timeout: int = 10) -> dict:
    """Make a request to the Caldera API."""
    import urllib.request
    base = _caldera_url()
    url = f"{base}{path}"
    body = json.dumps(data).encode() if data else None
    req = urllib.request.Request(
        url, method=method, data=body,
        headers={"KEY": _caldera_api_key(), "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode())


@app.get("/api/attacks/caldera/health")
async def caldera_health():
    """Check connectivity to the Caldera API."""
    base = _caldera_url()
    if not base:
        return {"status": "not_configured", "url": None}
    try:
        body = _caldera_request("/api/v2/health")
        return {"status": "connected", "url": base, "caldera": body}
    except Exception as exc:
        return {"status": "unreachable", "url": base, "error": str(exc)}


@app.get("/api/attacks/caldera/agents")
async def caldera_agents():
    """List Caldera agents (sandcat instances on GOAD VMs)."""
    base = _caldera_url()
    if not base:
        return {"agents": [], "status": "not_configured"}
    try:
        agents = _caldera_request("/api/v2/agents")
        return {"agents": agents, "count": len(agents), "status": "ok"}
    except Exception as exc:
        return {"agents": [], "count": 0, "status": "error", "error": str(exc)}


@app.get("/api/attacks/caldera/operations")
async def caldera_operations():
    """List Caldera operations."""
    base = _caldera_url()
    if not base:
        return {"operations": [], "status": "not_configured"}
    try:
        ops = _caldera_request("/api/v2/operations")
        return {"operations": ops, "count": len(ops), "status": "ok"}
    except Exception as exc:
        return {"operations": [], "count": 0, "status": "error", "error": str(exc)}


@app.api_route("/api/attacks/caldera/{path:path}", methods=["GET", "POST"])
async def caldera_proxy(path: str):
    """Generic passthrough proxy to the Caldera API.

    Routes ``/api/attacks/caldera/<anything>`` -> ``CALDERA_URL/<anything>``.
    """
    base = _caldera_url()
    if not base:
        raise HTTPException(status_code=503, detail="CALDERA_URL not configured")

    import urllib.request
    target = f"{base}/{path}"
    try:
        req = urllib.request.Request(
            target, method="GET",
            headers={"KEY": _caldera_api_key()},
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            body = json.loads(resp.read().decode())
        return body
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Caldera proxy error: {exc}")


# ---------------------------------------------------------------------------
# Serve UI
# ---------------------------------------------------------------------------
app.include_router(genai.router)
app.include_router(incident.router)
app.include_router(database.router)
app.include_router(finops.router)
app.include_router(kubernetes.router)
app.include_router(network.router)
app.include_router(openaev.router)
app.mount("/static", StaticFiles(directory=str(UI_DIR)), name="static")

@app.get("/", response_class=HTMLResponse)
async def serve_index():
    return FileResponse(str(UI_DIR / "index.html"))
