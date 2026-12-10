# Practical Works 7–8 — SaaS Backup and Recovery

## Scope

The experiment uses the existing multi-tenant SaaS and its SQLite database at `/app/data/saas.sqlite`. Projects, analyses, manifests, reports, tokens and usage are all stored in that database; no separate customer file storage is required. Seven **project** records are used because project creation is not constrained by analysis allowances.

A dedicated Docker Compose project `cc-pw78` isolates the experiment from Practical Works 5–6. Backups and evidence are stored on the host under `artifacts/saas78`, outside the working Docker volume.

## Recovery procedure

- Use SQLite online backup (`sqlite3.Connection.backup`) rather than copying a live database file.
- Create five projects, take a consistent backup, then create two more projects and verify seven.
- Record `snapshot_at` and `failure_started_at`.
- Stop the application, remove only the dedicated working volume and restart with an empty volume.
- Verify an empty project list and `404` responses for old IDs.
- Restore with the application stopped, using a one-off container and the host backup mounted read-only.
- Verify exact JSON equality for the five original projects and absence of the two post-backup projects.
- Create and read a new project to verify writes.
- Stop the recovery timer only after both restored reads and the new write/read succeed.

## Objectives and measurements

Targets are fixed before the experiment: **RTO = 300 seconds**, **RPO = 300 seconds**.

```text
Recovery time = recovery_verified_at - failure_started_at
Potential data loss window = failure_started_at - snapshot_at
```

The expected actual loss is two records. Meeting a time-based RPO does not imply zero lost records.

Exactly five original records return because records 6–7 were committed after the snapshot. More frequent backups reduce the potential data loss window; less frequent backups increase it, with storage/I/O/retention trade-offs.

## Milestones and Definition of Done

### `saas_backup_tooling`

- Administrative `saas-backup` and `saas-restore` CLI commands are implemented.
- Backup uses SQLite online backup, integrity checks, atomic files and SHA-256 manifests.
- Restore validates input, requires explicit replacement and writes atomically.
- Offline tests cover round-trip recovery, exact content, overwrite protection and corruption.

### `saas_backup_dataset`

- A fresh dedicated Docker environment is started.
- Five records are created through the API and saved with IDs/content.
- Backup is copied outside the working volume and its hash verified.
- Two additional records are created; API evidence shows all seven.

### `saas_failure_restore`

- Failure start and recovery verification timestamps are recorded.
- Working volume is deleted; empty list and old-record rejection are verified.
- Clean restore returns exactly five original records with matching content.
- Post-backup records are absent; new write/read succeeds.
- RTO, RPO, data loss window and two lost records are measured and reported honestly.

### `saas78_report`

- README reproduces the experiment and cleanup.
- One combined Markdown report covers Practical Works 7 and 8; no PDF is generated yet.
- Screenshots and raw API evidence show seven before failure, unavailable records after failure, five after restore, new write and timings.
- Full lint/offline tests and roadmap checks pass.

## Evidence

Generated evidence is stored under `artifacts/saas78`. Authorization headers are not included in saved evidence. The Docker experiment is not part of the default offline test suite. After a run, `make saas78-panels` regenerates the five HTML panels and Playwright PNG screenshots from the same saved JSON evidence.
