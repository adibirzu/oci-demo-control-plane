"""Topology-safe C7 security-jobs protocol and redaction helpers."""

from __future__ import annotations

import ipaddress
import re
from typing import Any, Literal, Mapping, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

PROTOCOL_VERSION = "c7.security-jobs.v1"
CANONICAL_OPERATIONS = (
    "network_recon",
    "vulnerability_scan",
    "http_probe",
    "ssl_check",
    "dns_recon",
    "cloud_guard_check",
    "waf_analysis",
    "vss_scan",
    "owasp_check",
    "credential_audit",
)
TERMINAL_STATUSES = frozenset({"ok", "timeout", "error"})

_HOSTNAME = re.compile(
    r"(?=.{1,253}\Z)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)"
    r"(?:\.(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?))+\Z",
    re.IGNORECASE,
)
_REFERENCE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,199}$")
_URL = re.compile(r"(?i)\b(?:https?|ssh|tcp)://[^\s,;]+")
_OCID = re.compile(r"ocid1\.[a-z0-9._-]+", re.IGNORECASE)
_IP = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_SECRET = re.compile(r"(?i)(?:bearer\s+\S+|(?:token|password|api[_-]?key|credential)\s*[:=]\s*\S+)")
_SENSITIVE_KEYS = frozenset({
    "authorization", "command", "credential", "endpoint", "hostname", "ip", "password",
    "raw", "raw_output", "secret", "stderr", "stdout", "token", "url",
})


def normalize_hostname(value: str) -> str:
    normalized = str(value or "").strip().lower().rstrip(".")
    if not _HOSTNAME.fullmatch(normalized):
        raise ValueError("target must be a hostname without a URL path")
    try:
        ipaddress.ip_address(normalized)
    except ValueError:
        return normalized
    raise ValueError("IP literals are not accepted")


class SecurityJobRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    authorization_id: str = Field(min_length=1, max_length=200)
    operation: str
    target: str
    trace_id: str = Field(min_length=1, max_length=200)
    timeout_seconds: int = Field(default=30, ge=1, le=120)

    @field_validator("authorization_id", "trace_id")
    @classmethod
    def validate_reference(cls, value: str) -> str:
        if not _REFERENCE.fullmatch(value):
            raise ValueError("reference contains unsupported characters")
        return value

    @field_validator("operation")
    @classmethod
    def validate_operation(cls, value: str) -> str:
        if value not in CANONICAL_OPERATIONS:
            raise ValueError("operation is not supported")
        return value

    @field_validator("target")
    @classmethod
    def validate_target(cls, value: str) -> str:
        return normalize_hostname(value)


class ReadinessResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["ready", "not_ready"]
    protocol_version: Literal["c7.security-jobs.v1"] = PROTOCOL_VERSION
    operations: list[str]
    approved_image: bool


class JobAcceptedResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job_id: str
    status: Literal["queued"]
    trace_id: str


class JobResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job_id: str
    authorization_id: str
    operation: str
    target_label: str
    trace_id: str
    status: Literal["queued", "running", "ok", "timeout", "error"]
    created_at: str
    started_at: Optional[str]
    completed_at: Optional[str]
    evidence: list[dict[str, Any]]


def sanitize_evidence(value: Any) -> list[dict[str, Any]]:
    """Return bounded structured evidence without secrets, topology, URLs, or raw output."""
    items = value if isinstance(value, (list, tuple)) else [value]
    safe: list[dict[str, Any]] = []
    total = 0
    for item in items[:50]:
        sanitized = _sanitize_item(item)
        rendered_size = len(str(sanitized))
        if total + rendered_size > 32_000:
            break
        safe.append(sanitized)
        total += rendered_size
    return safe


def _sanitize_item(item: Any) -> dict[str, Any]:
    if not isinstance(item, Mapping):
        return {"summary": _sanitize_text(str(item))}
    result: dict[str, Any] = {}
    for key, value in item.items():
        safe_key = str(key)[:80]
        normalized_key = safe_key.lower().replace("-", "_")
        if normalized_key in _SENSITIVE_KEYS:
            result[safe_key] = "<redacted>"
        elif isinstance(value, str):
            result[safe_key] = _sanitize_text(value)
        elif isinstance(value, (bool, int, float)) or value is None:
            result[safe_key] = value
        elif isinstance(value, Mapping):
            result[safe_key] = _sanitize_item(value)
        elif isinstance(value, (list, tuple)):
            result[safe_key] = [
                _sanitize_item(entry) if isinstance(entry, Mapping) else _sanitize_text(str(entry))
                for entry in value[:20]
            ]
    return result


def _sanitize_text(value: str) -> str:
    text = _URL.sub("<redacted>", value)
    text = _OCID.sub("<redacted>", text)
    text = _SECRET.sub("<redacted>", text)

    def redact_ip(match: re.Match[str]) -> str:
        try:
            ipaddress.ip_address(match.group(0))
            return "<redacted>"
        except ValueError:
            return match.group(0)

    return _IP.sub(redact_ip, text)[:1000]
