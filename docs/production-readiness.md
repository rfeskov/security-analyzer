# Production-readiness plan

## Purpose

This document defines production gates for the service. Feature milestones and research milestones alone do not certify production readiness.

The roadmap distinguishes:

- **Implemented:** code, tests and source evidence exist.
- **Verified:** required behavior and external checks have been executed.
- **Production-accepted:** a `production_gate` milestone is `done`, all required verification records are present, and the actual checks referenced by those records passed.

`make progress` validates roadmap structure, dependencies, evidence paths and verification-record presence. It does not independently re-run external infrastructure checks and cannot judge their truth. Empty placeholders, fabricated URLs or `todo` records must never be used to complete a gate.

## Release targets

### Read-only observatory

Publishes curated frozen snapshots over HTTPS. This is the first production target and does not require `public_jobs`.

### Research instrument

Produces a validated, reproducible dataset and statistical analysis. Its quality gates are `pilot`, `manual_validation`, `statistical_analysis` and `research_release`. Service reliability and research validity are separate requirements.

### Public analysis service

Allows users to submit repositories for analysis. This is an optional later product with stronger authentication, abuse-prevention and worker-isolation requirements.

## Production sequence

```text
remote_tui
    │
    ▼
release_engineering
    │
    ▼
snapshot_lifecycle
    │
    ▼
security_privacy_hardening
    │
    ▼
operations_readiness
    │
    ▼
performance_reliability
    │
    ▼
public_read_only
    │
    ├── optional: public_jobs
    └── later: research_release
```

Research milestones can proceed independently according to their own dependencies, but no production-facing milestone may bypass unfinished dependencies.

## Gate definitions

### `release_engineering`

Required implementation:

- Clean remote CI execution.
- Verified wheel and Docker image builds.
- Non-root container runtime and minimal production image.
- Versioned release artifacts and changelog.
- SBOM and source/dependency/container scanning.
- Artifact hashes and image digest.
- Fixable high/critical container findings block the release. A full scan including unfixed findings is retained, and every remaining unfixed class requires an explicit `unfixed_vulnerability_review`; `--ignore-unfixed` may only be used for the separate fixable-findings gate, never to discard the full report.

Required verification records:

- `ci_run_url`;
- `container_image_digest`;
- `sbom_report`;
- `dependency_scan_report`;
- `container_scan_report`;
- `unfixed_vulnerability_review`;
- `release_artifacts_manifest`;
- `verified_at`.

### `snapshot_lifecycle`

Required implementation:

- Multiple immutable persistent snapshots.
- Atomic `latest` publication only after successful build/validation.
- Previous-snapshot rollback.
- Retention and deletion policy.
- Backup format and restore procedure.
- Schema upgrade and rollback procedure.

Required verification records:

- `multi_snapshot_test`;
- `atomic_publication_test`;
- `rollback_test`;
- `backup_restore_test`;
- `retention_policy`;
- `schema_upgrade_test`;
- `verified_at`.

Restore and rollback tests must use a fresh environment and identify the dataset version tested.

### `security_privacy_hardening`

Required implementation:

- Written threat model for read-only hosting and future workers.
- Security tests for HTTP, storage, downloads and public DTOs.
- Contributor privacy and pseudonymization policy.
- Raw-data redistribution and source-license review.
- Service vulnerability-reporting policy and secret-handling review.

Required verification records:

- `threat_model`;
- `security_test_report`;
- `privacy_review`;
- `redistribution_license_review`;
- `vulnerability_reporting_policy`;
- `verified_at`.

### `operations_readiness`

Required implementation:

- Production HTTPS deployment with Caddy or equivalent.
- Startup, health and readiness checks.
- Structured sanitized logs, metrics and alerting.
- SLOs and capacity ownership.
- Deployment, rollback and incident-response runbooks.

Required verification records:

- `https_smoke_test`;
- `deployment_runbook`;
- `rollback_runbook`;
- `monitoring_alerting_test`;
- `slo_document`;
- `incident_response_runbook`;
- `verified_at`.

### `performance_reliability`

Required implementation:

- Load tests using a documented dataset size.
- Concurrent request and export tests.
- Timeout and storage-failure behavior.
- CPU, memory, disk and concurrency limits.
- Capacity assumptions and resource-cost estimate.

Required verification records:

- `load_test_report`;
- `concurrency_test_report`;
- `failure_recovery_test`;
- `resource_limits_document`;
- `capacity_report`;
- `verified_at`.

### `public_read_only`

This milestone is the final public deployment acceptance after all preceding gates.

Required verification records:

- `public_https_smoke_test`;
- `public_write_endpoints_disabled_test`;
- `public_privacy_review`;
- `backup_restore_test`;
- `rollback_test`;
- `verified_at`.

The production URL must serve the frozen dataset, visitors must not be able to trigger writes/jobs, and rollback/restore evidence must apply to the deployed release.

### `public_jobs`

Optional and not required for the read-only product.

Required verification records:

- `authentication_test`;
- `quota_abuse_test`;
- `ssrf_test_report`;
- `worker_isolation_test`;
- `job_recovery_test`;
- `verified_at`.

The existing interface plan additionally requires idempotency, repository URL restrictions, DNS-rebinding defenses, resource limits and sanitized logs/artifacts.

## Verification schema

Production-facing milestones in `roadmap.yaml` use:

```yaml
production_gate: true
verification:
  required:
    - ci_run_url
    - container_image_digest
    - verified_at
  records:
    ci_run_url: https://github.com/example/actions/runs/123
    container_image_digest: sha256:...
    verified_at: "2026-11-25T00:00:00Z"
```

While a gate is `pending` or `in_progress`, `records` may be empty or partial. To set `status: done`:

1. All dependencies must be `done`.
2. Source `evidence` must exist.
3. Every required verification record must be non-empty.
4. `verified_at` must identify the actual verification run.
5. The referenced checks must genuinely have passed.

Records can be URLs, image digests, report paths or other reviewable identifiers. They must not contain tokens, credentials or private URLs with embedded secrets.

## Current next gate

`release_engineering` is next. Public HTTPS deployment must not be started as `public_read_only=done` before snapshot lifecycle, security/privacy, operations and reliability gates are complete.
