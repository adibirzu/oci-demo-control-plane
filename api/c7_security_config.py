"""Fail-closed runtime, target-inventory, and authorization configuration for C7."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from types import MappingProxyType
from typing import Any, Iterable, Mapping, Protocol

try:
    from control_plane.api.c7_security_contract import CANONICAL_OPERATIONS, normalize_hostname
except ModuleNotFoundError:
    from api.c7_security_contract import CANONICAL_OPERATIONS, normalize_hostname

_DIGEST = re.compile(r"^sha256:[a-f0-9]{64}$")
_LABEL = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")


def _truthy(value: str | None) -> bool:
    return str(value or "").strip().lower() in {"1", "true", "yes", "on"}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class C7RuntimeConfig:
    bearer_token: str
    c1_prerequisites_published: bool
    c5_inventory_published: bool
    approved_image_attested: bool
    approved_image_digest: str
    worker_identity: str
    enabled_operations: tuple[str, ...]
    queue_limit: int = 25
    worker_heartbeat_ttl_seconds: int = 45

    def __post_init__(self) -> None:
        operations = tuple(dict.fromkeys(
            operation for operation in self.enabled_operations if operation in CANONICAL_OPERATIONS
        ))
        object.__setattr__(self, "enabled_operations", operations)
        object.__setattr__(self, "queue_limit", max(1, min(int(self.queue_limit), 1000)))

    @property
    def approved_image_is_valid(self) -> bool:
        return self.approved_image_attested and bool(_DIGEST.fullmatch(self.approved_image_digest))

    @classmethod
    def from_env(cls) -> "C7RuntimeConfig":
        requested = tuple(filter(None, (
            entry.strip() for entry in os.getenv("C7_SECURITY_JOBS_OPERATIONS", "").split(",")
        )))
        return cls(
            bearer_token=os.getenv("C7_SECURITY_JOBS_TOKEN", "").strip(),
            c1_prerequisites_published=_truthy(os.getenv("C7_C1_PREREQUISITES_PUBLISHED")),
            c5_inventory_published=_truthy(os.getenv("C7_C5_TARGET_INVENTORY_PUBLISHED")),
            approved_image_attested=_truthy(os.getenv("C7_APPROVED_IMAGE_ATTESTED")),
            approved_image_digest=os.getenv("C7_APPROVED_KALI_IMAGE_DIGEST", "").strip().lower(),
            worker_identity=os.getenv("C7_SECURITY_JOBS_WORKER_IDENTITY", "").strip(),
            enabled_operations=requested,
            queue_limit=int(os.getenv("C7_SECURITY_JOBS_QUEUE_LIMIT", "25")),
            worker_heartbeat_ttl_seconds=int(os.getenv("C7_WORKER_HEARTBEAT_TTL_SECONDS", "45")),
        )


@dataclass(frozen=True)
class AuthorizationGrant:
    authorization_id: str
    target_labels: tuple[str, ...]
    operations: tuple[str, ...]
    expires_at: datetime

    def is_active_for(self, target_label: str, operation: str, now: datetime | None = None) -> bool:
        current = now or _utcnow()
        expiry = self.expires_at
        if expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=timezone.utc)
        return current < expiry and target_label in self.target_labels and operation in self.operations


class AuthorizationRegistry(Protocol):
    def get(self, authorization_id: str) -> AuthorizationGrant | None: ...


class StaticAuthorizationRegistry:
    def __init__(self, grants: Iterable[AuthorizationGrant]) -> None:
        self._grants = MappingProxyType({grant.authorization_id: grant for grant in grants})

    def get(self, authorization_id: str) -> AuthorizationGrant | None:
        return self._grants.get(authorization_id)


class JsonAuthorizationRegistry:
    """Reload grants from a mounted secret/file so revocation and expiry fail closed."""

    def __init__(self, path: str | Path | None = None, inline_json: str | None = None) -> None:
        self._path = Path(path) if path else None
        self._inline_json = inline_json

    def get(self, authorization_id: str) -> AuthorizationGrant | None:
        try:
            raw = self._path.read_text() if self._path else (self._inline_json or "[]")
            entries = json.loads(raw)
            if not isinstance(entries, list):
                return None
            for entry in entries:
                if isinstance(entry, Mapping) and entry.get("authorization_id") == authorization_id:
                    return _parse_grant(entry)
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            return None
        return None

    @classmethod
    def from_env(cls) -> "JsonAuthorizationRegistry":
        path = os.getenv("C7_SECURITY_JOBS_AUTHORIZATION_FILE", "").strip()
        inline = os.getenv("C7_SECURITY_JOBS_AUTHORIZATIONS_JSON", "").strip()
        return cls(path=path or None, inline_json=inline or None)


class TargetInventory:
    def __init__(self, targets: Mapping[str, str]) -> None:
        normalized: dict[str, str] = {}
        for hostname, label in targets.items():
            try:
                safe_hostname = normalize_hostname(hostname)
            except ValueError:
                continue
            safe_label = str(label).strip().lower()
            if _LABEL.fullmatch(safe_label):
                normalized[safe_hostname] = safe_label
        self._targets = MappingProxyType(normalized)
        self._hostnames = MappingProxyType({label: hostname for hostname, label in normalized.items()})

    def __len__(self) -> int:
        return len(self._targets)

    def resolve(self, hostname: str) -> str | None:
        try:
            return self._targets.get(normalize_hostname(hostname))
        except ValueError:
            return None

    def hostname_for_label(self, label: str) -> str:
        hostname = self._hostnames.get(label)
        if not hostname:
            raise KeyError("target label is not in the current lab inventory")
        return hostname

    @classmethod
    def from_env(cls) -> "TargetInventory":
        raw = os.getenv("C7_SECURITY_JOBS_TARGETS_JSON", "").strip()
        try:
            value = json.loads(raw or "{}")
            return cls(value if isinstance(value, Mapping) else {})
        except json.JSONDecodeError:
            return cls({})


def _parse_grant(entry: Mapping[str, Any]) -> AuthorizationGrant | None:
    try:
        expires_at = datetime.fromisoformat(str(entry["expires_at"]).replace("Z", "+00:00"))
        targets = tuple(str(value) for value in entry["target_labels"])
        operations = tuple(value for value in entry["operations"] if value in CANONICAL_OPERATIONS)
        if not targets or not operations:
            return None
        return AuthorizationGrant(
            authorization_id=str(entry["authorization_id"]),
            target_labels=targets,
            operations=operations,
            expires_at=expires_at,
        )
    except (KeyError, TypeError, ValueError):
        return None
