from __future__ import annotations

import inspect
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from api.c7_security_store import C7JobStore, NewC7Job
from api.c7_security_worker import AdapterFailure, AdapterTimeout, FixedCommandAdapter, KaliSecurityWorker, sanitize_evidence
from api.routers import c7_security_jobs


def _new(trace_id: str = "trace-a", timeout_seconds: int = 30) -> NewC7Job:
    return NewC7Job(
        authorization_id="auth-a", operation="http_probe", target="owned-lab.example",
        target_label="fixture-web", trace_id=trace_id, timeout_seconds=timeout_seconds,
    )


def test_claim_is_atomic_across_concurrent_workers(tmp_path):
    store = C7JobStore(tmp_path / "jobs.sqlite3")
    created = store.enqueue(_new())
    with ThreadPoolExecutor(max_workers=2) as pool:
        claims = list(pool.map(lambda identity: store.claim_next(identity), ("worker-a", "worker-b")))
    claimed = [claim for claim in claims if claim is not None]
    assert len(claimed) == 1
    assert claimed[0].job_id == created.job_id
    assert store.get(created.job_id).status == "running"


def test_expired_queued_job_is_marked_timeout_without_claim(tmp_path):
    store = C7JobStore(tmp_path / "jobs.sqlite3")
    created = store.enqueue(_new(timeout_seconds=1))
    claim = store.claim_next("worker-a", now=datetime.now(timezone.utc) + timedelta(seconds=2))
    assert claim is None
    assert store.get(created.job_id).status == "timeout"


def test_worker_records_ok_timeout_and_adapter_error_as_sanitized_results(tmp_path):
    store = C7JobStore(tmp_path / "jobs.sqlite3")
    jobs = [store.enqueue(_new(trace)) for trace in ("trace-ok", "trace-timeout", "trace-error")]
    outcomes = iter((
        [{"summary": "host 203.0.113.8 token=secret", "url": "https://internal.invalid/path"}],
        AdapterTimeout("deadline exceeded with partial 198.51.100.7"),
        AdapterFailure("adapter at http://10.0.0.9 failed password=hunter2"),
    ))

    def adapter(_job):
        outcome = next(outcomes)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    worker = KaliSecurityWorker(
        store=store, worker_identity="worker-a", adapters={"http_probe": adapter},
        uid_provider=lambda: 10001, runtime_ready=lambda: True,
        target_resolver=lambda _label: "owned-lab.example",
    )
    assert [worker.run_once().status for _ in range(3)] == ["ok", "timeout", "error"]
    rendered = str([store.get(job.job_id).evidence for job in jobs])
    for forbidden in ("203.0.113.8", "198.51.100.7", "10.0.0.9", "secret", "hunter2", "internal.invalid"):
        assert forbidden not in rendered


def test_worker_refuses_root_or_unapproved_runtime(tmp_path):
    store = C7JobStore(tmp_path / "jobs.sqlite3")
    root_job = store.enqueue(_new("trace-root"))
    root_worker = KaliSecurityWorker(
        store=store, worker_identity="worker-a", adapters={"http_probe": lambda _job: []},
        uid_provider=lambda: 0, runtime_ready=lambda: True,
        target_resolver=lambda _label: "owned-lab.example",
    )
    assert root_worker.run_once().status == "error"
    unapproved_job = store.enqueue(_new("trace-unapproved"))
    unapproved_worker = KaliSecurityWorker(
        store=store, worker_identity="worker-a", adapters={"http_probe": lambda _job: []},
        uid_provider=lambda: 10001, runtime_ready=lambda: False,
        target_resolver=lambda _label: "owned-lab.example",
    )
    assert unapproved_worker.run_once().status == "error"
    assert store.get(root_job.job_id).evidence == []
    assert store.get(unapproved_job.job_id).evidence == []


def test_sanitizer_is_bounded_and_router_never_invokes_subprocess():
    evidence = sanitize_evidence([{"output": "A" * 20_000, "credential": "secret"}] * 200)
    assert len(evidence) <= 50
    assert len(str(evidence)) < 40_000
    assert "secret" not in str(evidence)
    assert "subprocess" not in inspect.getsource(c7_security_jobs)


def test_fixed_adapter_never_uses_a_shell(monkeypatch):
    calls = []

    def fake_run(args, **kwargs):
        calls.append((args, kwargs))
        return subprocess.CompletedProcess(args=args, returncode=0, stdout="safe", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    adapter = FixedCommandAdapter("native", "/opt/c7/adapters/native", allowed_operations={"http_probe"})
    adapter(_new())
    assert calls[0][1].get("shell") is False
    assert calls[0][0] == [
        "/opt/c7/adapters/native", "--operation", "http_probe", "--target", "owned-lab.example"
    ]
