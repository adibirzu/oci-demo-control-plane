from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.c7_security_config import AuthorizationGrant, C7RuntimeConfig, StaticAuthorizationRegistry, TargetInventory
from api.c7_security_store import C7JobStore
from api.routers.c7_security_jobs import C7SecurityJobsService, create_router

TOKEN = "test-dedicated-machine-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def _future(seconds: int = 300) -> datetime:
    return datetime.now(timezone.utc) + timedelta(seconds=seconds)


def _service(tmp_path, **overrides) -> C7SecurityJobsService:
    values = {
        "bearer_token": TOKEN,
        "c1_prerequisites_published": True,
        "c5_inventory_published": True,
        "approved_image_attested": True,
        "approved_image_digest": f"sha256:{'a' * 64}",
        "worker_identity": "c7-kali-worker",
        "enabled_operations": ("http_probe", "ssl_check"),
        "queue_limit": 10,
    }
    values.update(overrides)
    config = C7RuntimeConfig(**values)
    store = C7JobStore(tmp_path / "jobs.sqlite3")
    store.record_worker_heartbeat("c7-kali-worker")
    registry = StaticAuthorizationRegistry((AuthorizationGrant(
        authorization_id="auth-owned-lab",
        target_labels=("fixture-web",),
        operations=("http_probe", "ssl_check"),
        expires_at=_future(),
    ),))
    return C7SecurityJobsService(
        config=config,
        store=store,
        authorizations=registry,
        targets=TargetInventory({"owned-lab.example": "fixture-web"}),
    )


def _client(service: C7SecurityJobsService) -> TestClient:
    app = FastAPI()
    app.include_router(create_router(service))
    return TestClient(app)


def _request(**overrides):
    return {
        "authorization_id": "auth-owned-lab",
        "operation": "http_probe",
        "target": "owned-lab.example",
        "trace_id": "trace-fixture-01",
        "timeout_seconds": 30,
        **overrides,
    }


def test_all_endpoints_require_the_dedicated_bearer_token(tmp_path):
    client = _client(_service(tmp_path))
    assert client.get("/v1/security-jobs/ready").status_code == 401
    assert client.get("/v1/security-jobs/ready", headers={"Cookie": "session=browser-token"}).status_code == 401
    assert client.post("/v1/security-jobs", json=_request()).status_code == 401
    assert client.get("/v1/security-jobs/job-missing").status_code == 401
    assert client.get("/v1/security-jobs/ready", headers={"Authorization": "Bearer browser-session-token"}).status_code == 401


@pytest.mark.parametrize("change", [
    {"c1_prerequisites_published": False},
    {"c5_inventory_published": False},
    {"approved_image_attested": False},
    {"approved_image_digest": "latest"},
    {"enabled_operations": ()},
    {"bearer_token": ""},
])
def test_readiness_fails_closed_when_a_prerequisite_is_missing(tmp_path, change):
    service = _service(tmp_path, **change)
    response = _client(service).get("/v1/security-jobs/ready", headers=AUTH)
    if change == {"bearer_token": ""}:
        assert response.status_code == 503
    else:
        assert response.status_code == 200
        assert response.json() == {
            "status": "not_ready",
            "protocol_version": "c7.security-jobs.v1",
            "operations": list(service.config.enabled_operations),
            "approved_image": service.config.approved_image_is_valid,
        }


def test_readiness_requires_a_healthy_worker_and_non_empty_target_inventory(tmp_path):
    service = _service(tmp_path)
    service.store.clear_worker_heartbeat()
    assert _client(service).get("/v1/security-jobs/ready", headers=AUTH).json()["status"] == "not_ready"
    empty_store = C7JobStore(tmp_path / "empty.sqlite3")
    empty_store.record_worker_heartbeat("c7-kali-worker")
    service = C7SecurityJobsService(
        config=service.config,
        store=empty_store,
        authorizations=service.authorizations,
        targets=TargetInventory({}),
    )
    assert _client(service).get("/v1/security-jobs/ready", headers=AUTH).json()["status"] == "not_ready"


def test_ready_payload_and_job_payloads_are_exact_and_topology_safe(tmp_path):
    client = _client(_service(tmp_path))
    ready = client.get("/v1/security-jobs/ready", headers=AUTH)
    assert ready.json() == {
        "status": "ready",
        "protocol_version": "c7.security-jobs.v1",
        "operations": ["http_probe", "ssl_check"],
        "approved_image": True,
    }
    created = client.post("/v1/security-jobs", headers=AUTH, json=_request())
    assert created.status_code == 202
    assert set(created.json()) == {"job_id", "status", "trace_id"}
    assert created.json()["status"] == "queued"
    fetched = client.get(f"/v1/security-jobs/{created.json()['job_id']}", headers=AUTH)
    assert fetched.status_code == 200
    assert fetched.json() == {
        "job_id": created.json()["job_id"],
        "authorization_id": "auth-owned-lab",
        "operation": "http_probe",
        "target_label": "fixture-web",
        "trace_id": "trace-fixture-01",
        "status": "queued",
        "created_at": fetched.json()["created_at"],
        "started_at": None,
        "completed_at": None,
        "evidence": [],
    }
    rendered = str(fetched.json())
    assert "owned-lab.example" not in rendered
    assert "hexstrike" not in rendered.lower()
    assert "http://" not in rendered and "https://" not in rendered


@pytest.mark.parametrize(("change", "status"), [
    ({"authorization_id": ""}, 422),
    ({"authorization_id": "unknown"}, 403),
    ({"operation": "shell"}, 422),
    ({"target": "https://owned-lab.example/path"}, 422),
    ({"target": "192.0.2.10"}, 422),
    ({"target": "outside.example"}, 403),
    ({"timeout_seconds": 0}, 422),
    ({"timeout_seconds": 121}, 422),
    ({"command": "id"}, 422),
    ({"options": {"ports": "all"}}, 422),
])
def test_submission_rejects_unbounded_unauthorized_or_non_lab_input(tmp_path, change, status):
    response = _client(_service(tmp_path)).post("/v1/security-jobs", headers=AUTH, json=_request(**change))
    assert response.status_code == status
    assert "owned-lab.example" not in response.text


def test_submission_rejects_expired_authorization_before_queueing(tmp_path):
    service = _service(tmp_path)
    grant = replace(service.authorizations.get("auth-owned-lab"), expires_at=_future(-1))
    service = C7SecurityJobsService(
        config=service.config,
        store=service.store,
        targets=service.targets,
        authorizations=StaticAuthorizationRegistry((grant,)),
    )
    response = _client(service).post("/v1/security-jobs", headers=AUTH, json=_request())
    assert response.status_code == 403
    assert service.store.count_active() == 0


def test_duplicate_request_and_queue_saturation_fail_closed(tmp_path):
    service = _service(tmp_path, queue_limit=1)
    client = _client(service)
    first = client.post("/v1/security-jobs", headers=AUTH, json=_request())
    duplicate = client.post("/v1/security-jobs", headers=AUTH, json=_request())
    saturated = client.post(
        "/v1/security-jobs", headers=AUTH,
        json=_request(trace_id="trace-fixture-02", operation="ssl_check"),
    )
    assert first.status_code == 202
    assert duplicate.status_code == 409
    assert saturated.status_code == 429
