#!/usr/bin/env bash
set -euo pipefail

: "${C7_SECURITY_JOBS_URL:?C7_SECURITY_JOBS_URL is required}"
: "${C7_SECURITY_JOBS_TOKEN:?C7_SECURITY_JOBS_TOKEN is required}"
: "${C7_SECURITY_JOBS_TOKEN_SECRET_REF:?C7_SECURITY_JOBS_TOKEN_SECRET_REF is required}"
: "${C7_APPROVED_KALI_IMAGE_DIGEST:?C7_APPROVED_KALI_IMAGE_DIGEST is required}"
: "${C7_SECURITY_JOBS_WORKER_IDENTITY:?C7_SECURITY_JOBS_WORKER_IDENTITY is required}"
: "${C7_SECURITY_JOBS_OPERATIONS:?C7_SECURITY_JOBS_OPERATIONS is required}"
: "${C7_SECURITY_JOBS_TARGETS_JSON:?C7_SECURITY_JOBS_TARGETS_JSON is required}"

python3 - "${C7_SECURITY_JOBS_URL}" <<'PY'
import ipaddress
import sys
from urllib.parse import urlparse

parsed = urlparse(sys.argv[1])
host = parsed.hostname or ""
private_name = host.endswith((".internal", ".svc", ".svc.cluster.local"))
try:
    private_address = ipaddress.ip_address(host).is_private
except ValueError:
    private_address = False
if parsed.scheme != "https" or parsed.path not in {"", "/"} or not (private_name or private_address):
    raise SystemExit("C7 public endpoints are forbidden; configure private TLS only")
PY

response="$({
  printf 'header = "Authorization: Bearer %s"\n' "${C7_SECURITY_JOBS_TOKEN}"
  printf 'silent\nshow-error\nfail\nmax-time = 10\n'
} | curl --config - "${C7_SECURITY_JOBS_URL%/}/v1/security-jobs/ready")"

python3 - "${response}" "${C7_SECURITY_JOBS_TOKEN_SECRET_REF}" "${C7_SECURITY_JOBS_WORKER_IDENTITY}" <<'PY'
import json
import sys

payload = json.loads(sys.argv[1])
expected = {"status", "protocol_version", "operations", "approved_image"}
canonical = {
    "network_recon", "vulnerability_scan", "http_probe", "ssl_check", "dns_recon",
    "cloud_guard_check", "waf_analysis", "vss_scan", "owasp_check", "credential_audit",
}
if set(payload) != expected:
    raise SystemExit("C7 readiness payload has an unsafe or incomplete shape")
if payload["status"] != "ready" or payload["protocol_version"] != "c7.security-jobs.v1":
    raise SystemExit("C7 is not ready")
if payload["approved_image"] is not True or not payload["operations"]:
    raise SystemExit("C7 image or operation attestation is incomplete")
if not set(payload["operations"]).issubset(canonical):
    raise SystemExit("C7 published an unsupported operation")
print(json.dumps({
    "status": "ready",
    "protocol_version": payload["protocol_version"],
    "enabled_operation_count": len(payload["operations"]),
    "approved_image": True,
    "token_secret_reference": sys.argv[2],
    "worker_identity": sys.argv[3],
    "endpoint_configured": True,
}))
PY
