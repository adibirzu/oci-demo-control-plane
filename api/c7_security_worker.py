"""Non-root C7 Kali worker; the only C7 subprocess execution boundary."""

from __future__ import annotations

import argparse
import os
import resource
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping

try:
    from control_plane.api.c7_security_config import C7RuntimeConfig, TargetInventory
    from control_plane.api.c7_security_contract import CANONICAL_OPERATIONS, sanitize_evidence
    from control_plane.api.c7_security_store import C7JobRecord, C7JobStore, NewC7Job
except ModuleNotFoundError:
    from api.c7_security_config import C7RuntimeConfig, TargetInventory
    from api.c7_security_contract import CANONICAL_OPERATIONS, sanitize_evidence
    from api.c7_security_store import C7JobRecord, C7JobStore, NewC7Job


class AdapterFailure(RuntimeError):
    pass


class AdapterTimeout(TimeoutError):
    pass


@dataclass(frozen=True)
class AdapterJob:
    job_id: str
    operation: str
    target: str
    target_label: str
    timeout_seconds: int
    trace_id: str


class FixedCommandAdapter:
    """Invoke one fixed adapter entrypoint with validated, non-shell arguments."""

    def __init__(self, name: str, executable: str, *, allowed_operations: Iterable[str]) -> None:
        if name not in {"native", "hexstrike", "caldera", "pentagi", "villager"}:
            raise ValueError("unsupported C7 adapter")
        self.name = name
        self.executable = executable
        self.allowed_operations = frozenset(allowed_operations)

    def __call__(self, job: AdapterJob | NewC7Job) -> list[dict[str, Any]]:
        if job.operation not in self.allowed_operations or job.operation not in CANONICAL_OPERATIONS:
            raise AdapterFailure("operation is not mapped to this adapter")
        args = [self.executable, "--operation", job.operation, "--target", job.target]
        try:
            result = subprocess.run(
                args,
                capture_output=True,
                text=True,
                timeout=job.timeout_seconds,
                shell=False,
                cwd="/tmp",
                env={"PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C", "LC_ALL": "C"},
                preexec_fn=_apply_resource_limits,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise AdapterTimeout("adapter deadline exceeded") from exc
        except OSError as exc:
            raise AdapterFailure("adapter process could not start") from exc
        if result.returncode != 0:
            raise AdapterFailure("adapter returned an error")
        lines = [line.strip() for line in result.stdout.splitlines() if line.strip()]
        return [{"summary": line} for line in lines[:50]]


def _apply_resource_limits() -> None:
    resource.setrlimit(resource.RLIMIT_CPU, (120, 120))
    resource.setrlimit(resource.RLIMIT_FSIZE, (2 * 1024 * 1024, 2 * 1024 * 1024))
    resource.setrlimit(resource.RLIMIT_NOFILE, (128, 128))
    resource.setrlimit(resource.RLIMIT_NPROC, (64, 64))


class KaliSecurityWorker:
    def __init__(
        self,
        *,
        store: C7JobStore,
        worker_identity: str,
        adapters: Mapping[str, Callable[[AdapterJob], Any]],
        uid_provider: Callable[[], int] = os.geteuid,
        runtime_ready: Callable[[], bool],
        target_resolver: Callable[[str], str],
    ) -> None:
        self.store = store
        self.worker_identity = worker_identity
        self.adapters = dict(adapters)
        self.uid_provider = uid_provider
        self.runtime_ready = runtime_ready
        self.target_resolver = target_resolver

    def run_once(self) -> C7JobRecord | None:
        claimed = self.store.claim_next(self.worker_identity)
        if claimed is None:
            if self.uid_provider() != 0 and self.runtime_ready():
                self.store.record_worker_heartbeat(self.worker_identity)
            return None
        if self.uid_provider() == 0 or not self.runtime_ready():
            return self.store.complete(claimed.job_id, "error", [])
        try:
            target = self.target_resolver(claimed.target_label)
            adapter = self.adapters.get(claimed.operation)
            if adapter is None:
                raise AdapterFailure("operation has no approved adapter")
            evidence = adapter(AdapterJob(
                job_id=claimed.job_id,
                operation=claimed.operation,
                target=target,
                target_label=claimed.target_label,
                timeout_seconds=claimed.timeout_seconds,
                trace_id=claimed.trace_id,
            ))
            completed = self.store.complete(claimed.job_id, "ok", sanitize_evidence(evidence))
        except (AdapterTimeout, subprocess.TimeoutExpired) as exc:
            completed = self.store.complete(claimed.job_id, "timeout", [{"summary": str(exc)}])
        except (AdapterFailure, KeyError, OSError, RuntimeError) as exc:
            completed = self.store.complete(claimed.job_id, "error", [{"summary": str(exc)}])
        self.store.record_worker_heartbeat(self.worker_identity)
        return completed

    def run_forever(self, poll_seconds: float = 1.0) -> None:
        while True:
            self.run_once()
            time.sleep(max(0.1, poll_seconds))


def build_adapters(config: C7RuntimeConfig) -> dict[str, FixedCommandAdapter]:
    adapter_operations: dict[str, set[str]] = {}
    for operation in config.enabled_operations:
        adapter = os.getenv(f"C7_ADAPTER_{operation.upper()}", "native").strip().lower()
        if adapter not in {"native", "hexstrike", "caldera", "pentagi", "villager"}:
            continue
        adapter_operations.setdefault(adapter, set()).add(operation)
    instances = {
        name: FixedCommandAdapter(name, f"/opt/c7/adapters/{name}", allowed_operations=operations)
        for name, operations in adapter_operations.items()
    }
    return {
        operation: instances[name]
        for name, operations in adapter_operations.items()
        for operation in operations
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="OCI-DEMO C7 authorized security-job worker")
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--poll-seconds", type=float, default=1.0)
    args = parser.parse_args()
    config = C7RuntimeConfig.from_env()
    targets = TargetInventory.from_env()
    running_digest = os.getenv("C7_RUNNING_KALI_IMAGE_DIGEST", "").strip().lower()
    runtime_ready = lambda: config.approved_image_is_valid and running_digest == config.approved_image_digest
    worker = KaliSecurityWorker(
        store=C7JobStore(Path(os.getenv("C7_SECURITY_JOBS_DB_PATH", ".state/c7-security-jobs.sqlite3"))),
        worker_identity=config.worker_identity,
        adapters=build_adapters(config),
        runtime_ready=runtime_ready,
        target_resolver=targets.hostname_for_label,
    )
    if args.once:
        worker.run_once()
    else:
        worker.run_forever(args.poll_seconds)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "AdapterFailure", "AdapterTimeout", "FixedCommandAdapter", "KaliSecurityWorker", "sanitize_evidence",
]
