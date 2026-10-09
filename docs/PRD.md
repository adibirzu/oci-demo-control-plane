# Standalone OCI-DEMO Control Plane PRD

## Goal

Deliver a secure, independently installable OKE control plane that the OCI-DEMO
repository can consume as its approved integration and script-dispatch surface.

## Product boundary

The standalone project owns versioned component status, dynamic navigation,
allowlisted integrations, and authenticated asynchronous operations. It does not
expose arbitrary command execution or duplicate OCI-DEMO application routers.

## Compatibility

| Capability | Standalone control plane | OCI-DEMO control plane |
| --- | --- | --- |
| Health, component state, menus | Canonical public contract | Consumer of the contract |
| C7 security jobs | Canonical private integration | May link, not reimplement |
| Application-specific routers | Explicit capability adapters only | Broad application surface |
| Deployment | OKE/Kustomize | OCI-DEMO project orchestration |

## Acceptance criteria

1. Only health is publicly reachable; management and job APIs require identity.
2. Component status has an authoritative adapter, expiry, degraded state, and
   drives menus without restart.
3. Every script operation is allowlisted, idempotent, audited, time-bounded, and
   returns an asynchronous status record.
4. OKE is the supported runtime: private ingress, default-deny network policy,
   readiness/liveness checks, configurable low-cost profile, and rollback guide.
5. Builds are reproducible with a minimal context, locked dependencies, SBOM and
   vulnerability/secret/manifest validation gates.

