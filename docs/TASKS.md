# Delivery backlog

## P0 — security and runtime

- [ ] Add management identity middleware and endpoint authorization matrix.
- [ ] Bind C7 jobs to caller identity; deny cross-client reads.
- [ ] Add worker lease/heartbeat and reclaim expired running jobs.
- [ ] Enforce worker default-deny egress and fixed approved target resolution.
- [ ] Replace self-reported image digest checks with runtime provenance evidence.

## P0 — standalone release

- [ ] Deprecate the legacy public-VM Terraform path in favor of OKE/Kustomize.
- [ ] Add `.dockerignore`, dependency locking, and image build evidence.
- [ ] Add ingress, NetworkPolicy, PDB/HPA, state configuration, and low-cost overlay.
- [ ] Rewrite README with standalone install, OCI-DEMO integration, verification, and rollback.

## P1 — modular integrations

- [ ] Version a component/integration registry with status expiry and degraded states.
- [ ] Add an audited allowlisted OCI-DEMO script dispatcher with idempotency.
- [ ] Mount integration adapters only behind explicit enabled capabilities.
- [ ] Add contract tests for integration schemas, menu updates, authz, and failure modes.

