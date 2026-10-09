"""SQLite-backed atomic C7 security-job queue with immutable request fields."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

try:
    from control_plane.api.c7_security_contract import TERMINAL_STATUSES, sanitize_evidence
except ModuleNotFoundError:
    from api.c7_security_contract import TERMINAL_STATUSES, sanitize_evidence


class DuplicateJobError(RuntimeError):
    pass


class QueueSaturatedError(RuntimeError):
    pass


@dataclass(frozen=True)
class NewC7Job:
    authorization_id: str
    operation: str
    target: str
    target_label: str
    trace_id: str
    timeout_seconds: int


@dataclass(frozen=True)
class C7JobRecord:
    job_id: str
    authorization_id: str
    operation: str
    target_label: str
    trace_id: str
    timeout_seconds: int
    status: str
    created_at: str
    deadline_at: str
    started_at: str | None
    completed_at: str | None
    evidence: list[dict[str, Any]]
    worker_identity: str | None

    def response(self) -> dict[str, Any]:
        return {
            "job_id": self.job_id,
            "authorization_id": self.authorization_id,
            "operation": self.operation,
            "target_label": self.target_label,
            "trace_id": self.trace_id,
            "status": self.status,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "evidence": self.evidence,
        }


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


class C7JobStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(str(self.path), timeout=10, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA foreign_keys=ON")
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS c7_security_jobs (
                    job_id TEXT PRIMARY KEY,
                    request_key TEXT NOT NULL UNIQUE,
                    authorization_id TEXT NOT NULL,
                    operation TEXT NOT NULL,
                    target_label TEXT NOT NULL,
                    trace_id TEXT NOT NULL,
                    timeout_seconds INTEGER NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('queued','running','ok','timeout','error')),
                    created_at TEXT NOT NULL,
                    deadline_at TEXT NOT NULL,
                    started_at TEXT,
                    completed_at TEXT,
                    evidence_json TEXT NOT NULL DEFAULT '[]',
                    worker_identity TEXT
                );
                CREATE TABLE IF NOT EXISTS c7_security_job_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    job_id TEXT NOT NULL REFERENCES c7_security_jobs(job_id),
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS c7_worker_health (
                    singleton INTEGER PRIMARY KEY CHECK(singleton = 1),
                    worker_identity TEXT NOT NULL,
                    heartbeat_at TEXT NOT NULL
                );
                CREATE TRIGGER IF NOT EXISTS c7_jobs_immutable_request
                BEFORE UPDATE OF request_key, authorization_id, operation, target_label, trace_id,
                                 timeout_seconds, created_at, deadline_at ON c7_security_jobs
                BEGIN SELECT RAISE(ABORT, 'immutable C7 job request'); END;
            """)

    def enqueue(self, job: NewC7Job, queue_limit: int = 1000, now: datetime | None = None) -> C7JobRecord:
        created = now or _utcnow()
        request_key = hashlib.sha256(
            "\x1f".join((job.authorization_id, job.operation, job.target_label, job.trace_id)).encode()
        ).hexdigest()
        job_id = f"c7job-{uuid4().hex[:24]}"
        with self._connect() as connection:
            try:
                connection.execute("BEGIN IMMEDIATE")
                if connection.execute(
                    "SELECT 1 FROM c7_security_jobs WHERE request_key = ?", (request_key,)
                ).fetchone():
                    raise DuplicateJobError("duplicate C7 job request")
                active = connection.execute(
                    "SELECT COUNT(*) FROM c7_security_jobs WHERE status IN ('queued','running')"
                ).fetchone()[0]
                if active >= queue_limit:
                    raise QueueSaturatedError("C7 job queue is full")
                connection.execute(
                    """INSERT INTO c7_security_jobs
                       (job_id, request_key, authorization_id, operation, target_label, trace_id,
                        timeout_seconds, status, created_at, deadline_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, 'queued', ?, ?)""",
                    (
                        job_id, request_key, job.authorization_id, job.operation, job.target_label,
                        job.trace_id, job.timeout_seconds, _iso(created),
                        _iso(created + timedelta(seconds=job.timeout_seconds)),
                    ),
                )
                connection.execute(
                    "INSERT INTO c7_security_job_events(job_id, status, created_at) VALUES (?, 'queued', ?)",
                    (job_id, _iso(created)),
                )
                connection.commit()
            except (DuplicateJobError, QueueSaturatedError):
                connection.rollback()
                raise
        return self.get(job_id)

    def get(self, job_id: str) -> C7JobRecord | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM c7_security_jobs WHERE job_id = ?", (job_id,)
            ).fetchone()
        return self._record(row) if row else None

    def count_active(self) -> int:
        with self._connect() as connection:
            return int(connection.execute(
                "SELECT COUNT(*) FROM c7_security_jobs WHERE status IN ('queued','running')"
            ).fetchone()[0])

    def claim_next(self, worker_identity: str, now: datetime | None = None) -> C7JobRecord | None:
        claimed_at = now or _utcnow()
        claimed_iso = _iso(claimed_at)
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            expired = connection.execute(
                "SELECT job_id FROM c7_security_jobs WHERE status = 'queued' AND deadline_at <= ?",
                (claimed_iso,),
            ).fetchall()
            for row in expired:
                connection.execute(
                    "UPDATE c7_security_jobs SET status='timeout', completed_at=? WHERE job_id=? AND status='queued'",
                    (claimed_iso, row["job_id"]),
                )
                connection.execute(
                    "INSERT INTO c7_security_job_events(job_id,status,created_at) VALUES (?,'timeout',?)",
                    (row["job_id"], claimed_iso),
                )
            row = connection.execute(
                "SELECT job_id FROM c7_security_jobs WHERE status='queued' ORDER BY created_at, job_id LIMIT 1"
            ).fetchone()
            if not row:
                connection.commit()
                return None
            updated = connection.execute(
                """UPDATE c7_security_jobs SET status='running', started_at=?, worker_identity=?
                   WHERE job_id=? AND status='queued'""",
                (claimed_iso, worker_identity, row["job_id"]),
            )
            if updated.rowcount != 1:
                connection.rollback()
                return None
            connection.execute(
                "INSERT INTO c7_security_job_events(job_id,status,created_at) VALUES (?,'running',?)",
                (row["job_id"], claimed_iso),
            )
            connection.commit()
        return self.get(row["job_id"])

    def complete(self, job_id: str, status: str, evidence: Any, now: datetime | None = None) -> C7JobRecord:
        if status not in TERMINAL_STATUSES:
            raise ValueError("invalid terminal C7 job status")
        completed_at = _iso(now or _utcnow())
        safe_evidence = sanitize_evidence(evidence)
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            updated = connection.execute(
                """UPDATE c7_security_jobs SET status=?, completed_at=?, evidence_json=?
                   WHERE job_id=? AND status='running'""",
                (status, completed_at, json.dumps(safe_evidence), job_id),
            )
            if updated.rowcount != 1:
                connection.rollback()
                raise RuntimeError("C7 job is not running")
            connection.execute(
                "INSERT INTO c7_security_job_events(job_id,status,created_at) VALUES (?,?,?)",
                (job_id, status, completed_at),
            )
            connection.commit()
        record = self.get(job_id)
        if record is None:
            raise RuntimeError("C7 job disappeared after completion")
        return record

    def record_worker_heartbeat(self, worker_identity: str, now: datetime | None = None) -> None:
        with self._connect() as connection:
            connection.execute(
                """INSERT INTO c7_worker_health(singleton,worker_identity,heartbeat_at) VALUES (1,?,?)
                   ON CONFLICT(singleton) DO UPDATE SET worker_identity=excluded.worker_identity,
                                                        heartbeat_at=excluded.heartbeat_at""",
                (worker_identity, _iso(now or _utcnow())),
            )

    def worker_is_healthy(self, worker_identity: str, ttl_seconds: int, now: datetime | None = None) -> bool:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT worker_identity, heartbeat_at FROM c7_worker_health WHERE singleton=1"
            ).fetchone()
        if not row or row["worker_identity"] != worker_identity:
            return False
        heartbeat = datetime.fromisoformat(row["heartbeat_at"].replace("Z", "+00:00"))
        return (now or _utcnow()) - heartbeat <= timedelta(seconds=ttl_seconds)

    def clear_worker_heartbeat(self) -> None:
        with self._connect() as connection:
            connection.execute("DELETE FROM c7_worker_health")

    @staticmethod
    def _record(row: sqlite3.Row) -> C7JobRecord:
        try:
            evidence = json.loads(row["evidence_json"])
        except json.JSONDecodeError:
            evidence = []
        return C7JobRecord(
            job_id=row["job_id"], authorization_id=row["authorization_id"], operation=row["operation"],
            target_label=row["target_label"], trace_id=row["trace_id"], timeout_seconds=row["timeout_seconds"],
            status=row["status"], created_at=row["created_at"], deadline_at=row["deadline_at"],
            started_at=row["started_at"], completed_at=row["completed_at"], evidence=sanitize_evidence(evidence),
            worker_identity=row["worker_identity"],
        )
