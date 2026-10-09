from pathlib import Path
import sqlite3

from api.c7_security_migration import migrate_queue


ROOT = Path(__file__).resolve().parents[1]


def test_control_plane_publishes_c7_router():
    main = (ROOT / "api" / "main.py").read_text()
    assert "c7_security_jobs" in main
    assert "app.include_router(c7_security_jobs.router)" in main


def test_kubernetes_contract_is_private_secret_backed_and_non_root():
    manifest = (ROOT / "deploy" / "c7-security-jobs.yaml").read_text()
    assert "kind: ExternalSecret" in manifest
    assert "<C7_SECURITY_JOBS_TOKEN_VAULT_SECRET>" in manifest
    assert "type: ClusterIP" in manifest
    assert "runAsNonRoot: true" in manifest
    assert "runAsUser: 10001" in manifest
    assert "readOnlyRootFilesystem: true" in manifest
    assert 'drop: ["ALL"]' in manifest
    assert "automountServiceAccountToken: false" in manifest
    assert "persistentVolumeReclaimPolicy: Retain" in manifest
    assert "helm.sh/resource-policy: keep" in manifest
    assert "OBSERVEAI_C7_SECURITY_JOBS_TOKEN" not in manifest
    assert "HEXSTRIKE_URL" not in manifest


def test_verifier_does_not_print_token_or_accept_public_endpoint():
    verifier = (ROOT / "scripts" / "verify_c7_security_jobs.sh").read_text()
    assert "C7_SECURITY_JOBS_TOKEN" in verifier
    assert "Authorization: Bearer" in verifier
    assert "public endpoints are forbidden" in verifier
    assert "set -x" not in verifier


def test_c7_assets_are_owned_outside_observeai_lifecycle():
    manifest = (ROOT / "deploy" / "c7-security-jobs.yaml").read_text()
    assert "namespace: oci-demo-c7" in manifest
    assert "observeai" not in manifest.lower()
    assert "ownerReferences:" not in manifest


def test_legacy_generic_security_tool_proxies_are_disabled():
    main = (ROOT / "api" / "main.py").read_text()
    assert main.count('detail="Generic security-tool proxying is disabled"') == 2
    assert 'target = f"{base}/{path}"' not in main


def test_queue_migration_is_non_destructive_and_idempotent(tmp_path):
    source = tmp_path / "legacy.sqlite3"
    destination = tmp_path / "jobs.sqlite3"
    with sqlite3.connect(source) as connection:
        connection.execute("CREATE TABLE fixture(value TEXT)")
        connection.execute("INSERT INTO fixture(value) VALUES ('preserved')")

    assert migrate_queue(source, destination) is True
    assert migrate_queue(source, destination) is False
    assert source.exists()
    with sqlite3.connect(destination) as connection:
        assert connection.execute("SELECT value FROM fixture").fetchone()[0] == "preserved"


def test_control_plane_build_uses_patched_system_openssl_for_cryptography():
    dockerfile = (ROOT / "Dockerfile").read_text()
    requirements = (ROOT / "requirements.txt").read_text()

    assert "FROM rust:1.85-slim-bookworm AS rust-toolchain" in dockerfile
    assert "FROM python:3.11-slim-bookworm" in dockerfile
    assert "PIP_NO_BINARY=cryptography" in dockerfile
    assert "libc6-dev" in dockerfile
    assert "libssl-dev" in dockerfile
    assert "libssl3" in dockerfile
    assert "dpkg --compare-versions" in dockerfile
    assert "libssl.so.3" in dockerfile
    assert "cryptography==46.0.7" in requirements
