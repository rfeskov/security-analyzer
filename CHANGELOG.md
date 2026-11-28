# Changelog

## 0.1.0 — Unreleased

### Research pipeline

- Immutable raw snapshots with collection manifests and SHA-256 provenance.
- GHSA, OSV, deps.dev and Git collectors with pagination, retries and resume.
- SQLite/Alembic normalization and deterministic Parquet outputs.
- Maintenance concentration and remediation availability metrics.
- Right-censored remediation observations and validation reports.

### Interfaces

- Snapshot-scoped read-only FastAPI with exports and Swagger.
- Server-rendered Web UI with project/vulnerability timelines, filters, evidence and downloads.
- Local offline Textual TUI and remote TUI through the HTTP repository.

### Verification

- Offline unit, contract, integration, API, Web, Playwright, TUI and remote parity tests.
- Real Django vertical slice with independent HHI recalculation and deterministic rebuilds.
- Production-readiness roadmap with explicit verification records.

### Release engineering

- Multi-stage non-root production Docker image for read-only serving.
- Release manifest, Python SBOM and dependency-scan tooling.
