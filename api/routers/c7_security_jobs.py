"""Authenticated machine-to-machine API for OCI-DEMO C7 security jobs."""

from __future__ import annotations

import hmac
import os
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import ValidationError

try:
    from control_plane.api.c7_security_config import (
        AuthorizationRegistry, C7RuntimeConfig, JsonAuthorizationRegistry, TargetInventory,
    )
    from control_plane.api.c7_security_contract import (
        JobAcceptedResponse, JobResponse, PROTOCOL_VERSION, ReadinessResponse, SecurityJobRequest,
    )
    from control_plane.api.c7_security_store import C7JobStore, DuplicateJobError, NewC7Job, QueueSaturatedError
except ModuleNotFoundError:
    from api.c7_security_config import (
        AuthorizationRegistry, C7RuntimeConfig, JsonAuthorizationRegistry, TargetInventory,
    )
    from api.c7_security_contract import (
        JobAcceptedResponse, JobResponse, PROTOCOL_VERSION, ReadinessResponse, SecurityJobRequest,
    )
    from api.c7_security_store import C7JobStore, DuplicateJobError, NewC7Job, QueueSaturatedError


class C7SecurityJobsService:
    def __init__(
        self,
        *,
        config: C7RuntimeConfig,
        store: C7JobStore,
        authorizations: AuthorizationRegistry,
        targets: TargetInventory,
    ) -> None:
        self.config = config
        self.store = store
        self.authorizations = authorizations
        self.targets = targets

    def readiness(self) -> dict[str, Any]:
        worker_healthy = bool(self.config.worker_identity) and self.store.worker_is_healthy(
            self.config.worker_identity,
            self.config.worker_heartbeat_ttl_seconds,
        )
        ready = all((
            self.config.c1_prerequisites_published,
            self.config.c5_inventory_published,
            self.config.approved_image_is_valid,
            bool(self.config.enabled_operations),
            bool(self.config.bearer_token),
            bool(len(self.targets)),
            worker_healthy,
        ))
        return {
            "status": "ready" if ready else "not_ready",
            "protocol_version": PROTOCOL_VERSION,
            "operations": list(self.config.enabled_operations),
            "approved_image": self.config.approved_image_is_valid,
        }

    def enqueue(self, request: SecurityJobRequest) -> dict[str, Any]:
        if self.readiness()["status"] != "ready":
            raise HTTPException(status_code=503, detail="C7 security jobs are not ready")
        target_label = self.targets.resolve(request.target)
        if not target_label:
            raise HTTPException(status_code=403, detail="Target is outside the approved lab inventory")
        grant = self.authorizations.get(request.authorization_id)
        if not grant or not grant.is_active_for(target_label, request.operation):
            raise HTTPException(status_code=403, detail="Authorization is inactive or outside approved scope")
        try:
            record = self.store.enqueue(
                NewC7Job(
                    authorization_id=request.authorization_id,
                    operation=request.operation,
                    target=request.target,
                    target_label=target_label,
                    trace_id=request.trace_id,
                    timeout_seconds=request.timeout_seconds,
                ),
                queue_limit=self.config.queue_limit,
            )
        except DuplicateJobError as exc:
            raise HTTPException(status_code=409, detail="Duplicate security job request") from exc
        except QueueSaturatedError as exc:
            raise HTTPException(status_code=429, detail="Security job queue is at capacity") from exc
        return {"job_id": record.job_id, "status": "queued", "trace_id": record.trace_id}


_default_service: C7SecurityJobsService | None = None
_bearer = HTTPBearer(auto_error=False)


def get_default_service() -> C7SecurityJobsService:
    global _default_service
    if _default_service is None:
        state_path = Path(os.getenv("C7_SECURITY_JOBS_DB_PATH", ".state/c7-security-jobs.sqlite3"))
        _default_service = C7SecurityJobsService(
            config=C7RuntimeConfig.from_env(),
            store=C7JobStore(state_path),
            authorizations=JsonAuthorizationRegistry.from_env(),
            targets=TargetInventory.from_env(),
        )
    return _default_service


def _authenticate(
    service: C7SecurityJobsService,
    credentials: Optional[HTTPAuthorizationCredentials],
) -> None:
    token = service.config.bearer_token
    if not token:
        raise HTTPException(status_code=503, detail="C7 machine authentication is unavailable")
    if (
        credentials is None
        or credentials.scheme.lower() != "bearer"
        or not hmac.compare_digest(credentials.credentials, token)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Dedicated C7 bearer token required",
            headers={"WWW-Authenticate": "Bearer"},
        )


def create_router(service: C7SecurityJobsService | None = None) -> APIRouter:
    router = APIRouter(prefix="/v1/security-jobs", tags=["c7-security-jobs"])

    def resolve_service() -> C7SecurityJobsService:
        return service or get_default_service()

    def authenticated_service(
        resolved: C7SecurityJobsService = Depends(resolve_service),
        credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
    ) -> C7SecurityJobsService:
        _authenticate(resolved, credentials)
        return resolved

    @router.get("/ready", response_model=ReadinessResponse)
    async def readiness(resolved: C7SecurityJobsService = Depends(authenticated_service)) -> dict[str, Any]:
        return resolved.readiness()

    @router.post("", status_code=202, response_model=JobAcceptedResponse)
    async def submit_job(
        body: dict[str, Any],
        resolved: C7SecurityJobsService = Depends(authenticated_service),
    ) -> dict[str, Any]:
        try:
            request = SecurityJobRequest.model_validate(body)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail="Invalid security job request") from exc
        return resolved.enqueue(request)

    @router.get("/{job_id}", response_model=JobResponse)
    async def get_job(
        job_id: str,
        resolved: C7SecurityJobsService = Depends(authenticated_service),
    ) -> dict[str, Any]:
        if not job_id.startswith("c7job-") or len(job_id) > 40:
            raise HTTPException(status_code=404, detail="Security job was not found")
        record = resolved.store.get(job_id)
        if not record:
            raise HTTPException(status_code=404, detail="Security job was not found")
        return record.response()

    return router


router = create_router()
