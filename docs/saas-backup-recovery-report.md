# Practical Works 7–8 — SaaS Data Backup and Recovery

**Service:** Dependency Security SaaS  
**Student:** Rostislav Feskov, ISU 387251, group N4251c  
**Experiment:** local Docker Compose project `cc-pw78`  
**Latest verified run:** 2026-12-07  
**Overall result:** **PASS**

## 1. Environment and data storage

The existing multi-tenant SaaS stores projects, analyses, manifests, reports, tenants, token hashes, plans and usage in one SQLite database:

```text
/app/data/saas.sqlite
```

There is no separate customer file storage. Dependency manifests and generated reports are JSON columns inside SQLite, so one consistent database backup covers the complete scenario. Source code and migrations are versioned separately and are not customer data.

The experiment uses a dedicated Compose project and working volume:

```text
Docker Compose project: cc-pw78
Working volume:         cc-pw78_saas-data
Backup on the host:     artifacts/saas78/backup/saas-snapshot.sqlite
```

The backup is outside the working Docker volume and remains available after that volume is deleted. Administrative backup/restore operations are CLI commands, not public API endpoints.

Reproduce the complete experiment and regenerate the evidence panels with:

```bash
make setup
make saas78-demo
make saas78-panels
```

The runner resets only the dedicated `cc-pw78` environment and generated `artifacts/saas78` evidence. It does not remove the Practical Works 5–6 data. The panel command reads the saved JSON evidence, renders five HTML pages and captures their PNG screenshots with Playwright.

## 2. Practical Work 7 — Create a Backup

### 2.1 Five original records

Five distinct projects were created through the authenticated API using `POST /api/v1/projects`. Their IDs, names and timestamps were saved before backup.

| # | Name | Record ID |
|---:|---|---|
| 1 | `lab78-before-01` | `38c47a0d451044f1802bdae99474851e` |
| 2 | `lab78-before-02` | `541717d98fa045e6857874b61ff8f3ba` |
| 3 | `lab78-before-03` | `91d7812bd9114292aa7f46f2e3a76afb` |
| 4 | `lab78-before-04` | `9f73e7c695614eef9199a5174af32b01` |
| 5 | `lab78-before-05` | `af07a78baebd4ed096b78507c00dc764` |

### 2.2 Backup command and snapshot

The backup command uses Python's SQLite online backup API rather than copying a live database file:

```bash
obs saas-backup \
  --database /app/data/saas.sqlite \
  --output /app/data/saas-snapshot-<unique-id>.sqlite
```

The runner copies the result and manifest to the host, verifies the copied SHA-256, and removes the temporary backup from the working volume.

Actual manifest values:

```text
Snapshot at:       2026-12-07T17:59:38.621171+00:00
Completed at:      2026-12-07T17:59:38.626145+00:00
Backup size:       86016 bytes
Alembic revision:  c41f0e28a9d2
Integrity check:   ok
Foreign keys:      ok
SHA-256:           5bb947353d42b87928b34758feed1b99d89b6bd2bb34f724b7f0c1423820b81b
```

![Five original records and backup manifest](../artifacts/saas78/screenshots/S1.png)

### 2.3 Two additional records and seven before failure

After the backup completed, two more projects were created:

| # | Name | Record ID | Included in backup? |
|---:|---|---|---|
| 6 | `lab78-after-06` | `3ff928a5c7f24679bc46fc8b2e3c2dd6` | No |
| 7 | `lab78-after-07` | `784955c14fcd41448b3da5552ad1ddbd` | No |

`GET /api/v1/projects` then returned all seven records. The captured list was saved at `2026-12-07T17:59:39.185234+00:00`.

![Seven records before failure](../artifacts/saas78/screenshots/S2.png)

## 3. Practical Work 8 — Recover After a Failure

### 3.1 Failure simulation and unavailable records

The recovery timer started at:

```text
failure_started_at = 2026-12-07T17:59:39.185885+00:00
```

The application was stopped, its container was removed, and only `cc-pw78_saas-data` was deleted. A new empty volume was created when the application restarted. Migrations and synthetic tenant seed ran automatically, but no customer projects were present.

Verification results:

```text
GET /api/v1/projects       → 200, []
Seven previous project IDs → 404 {"detail":{"code":"not_found"}}
Verified at                 → 2026-12-07T17:59:42.164311+00:00
```

The host backup remained intact and its SHA-256 did not change.

![Empty application and unavailable previous records](../artifacts/saas78/screenshots/S3.png)

### 3.2 Restore into a clean data store

The application was stopped during restoration. A one-off container attached the host backup read-only and ran:

```bash
obs saas-restore \
  --backup /backup/saas-snapshot.sqlite \
  --database /app/data/saas.sqlite \
  --replace
```

The restore helper validated SQLite integrity and foreign keys, wrote through a temporary file, atomically replaced the clean database, and verified that the restored hash matched the backup.

```text
restore_completed_at = 2026-12-07T17:59:44.626579+00:00
```

After restart, the application returned exactly the five original projects. Their complete JSON representations, including IDs, names and creation timestamps, matched `records-before-backup.json` exactly.

The two post-backup projects were absent and their IDs returned `404`. Therefore, **two records were actually lost**.

![Five original records after recovery](../artifacts/saas78/screenshots/S4.png)

### 3.3 New write after recovery

A new project was created and read back successfully:

```json
{
  "created_at": "2026-12-07T17:59:46.912877Z",
  "id": "4faa06e2b08641b892848765ebc19375",
  "name": "lab78-after-recovery-08"
}
```

The creation returned `201 Created`; `GET /api/v1/projects/4faa06e2b08641b892848765ebc19375` returned `200 OK` with identical content. The list then contained six records: five restored originals and one newly created record.

Recovery was considered complete only after restored reads and this new write/read both succeeded:

```text
read_verified_at      = 2026-12-07T17:59:46.910353+00:00
recovery_verified_at  = 2026-12-07T17:59:46.932164+00:00
```

![Post-recovery write and RTO/RPO results](../artifacts/saas78/screenshots/S5.png)

## 4. Timing Measurements and Objectives

Targets were fixed in the experiment code before execution:

- **RTO:** 300 seconds (5 minutes).
- **RPO:** 300 seconds (5 minutes).

Calculations:

```text
Recovery time = recovery_verified_at - failure_started_at
Potential data loss window = failure_started_at - snapshot_at
```

| Measurement | Actual | Target | Result |
|---|---:|---:|---|
| Recovery time | **7.746 s** | ≤ 300 s | **Met** |
| Potential data loss window | **0.565 s** | ≤ 300 s | **Met** |
| Original records recovered | **5 / 5** | 5 | Pass |
| Recovered content matches | **Yes** | Exact match | Pass |
| Records actually lost | **2** | Measured, not a target | 2 lost |
| New post-recovery write/read | **Success** | Must succeed | Pass |

The two lost records are `lab78-after-06` and `lab78-after-07`. Losing two records while meeting RPO is not contradictory: RPO is a time window, not a guarantee of zero lost records.

## 5. Why Exactly Five Records Were Recovered

The snapshot was taken after records 1–5 were committed. Records 6–7 were created later and were never part of that SQLite snapshot. Restoring the backup therefore returned the database to the five-record state. The post-recovery record 08 is new and is not counted among the restored originals.

For regular operation, meeting the proposed five-minute RPO would require backups at least every five minutes, plus retention and integrity checks. More frequent backups move the snapshot closer to a failure, reducing the potential data loss window and usually the number of records at risk. Less frequent backups increase that window. The trade-offs are backup storage, database I/O and retention management.

## 6. Evidence and Verification

Raw evidence is stored under `artifacts/saas78/`:

- `backup/saas-snapshot.sqlite` and `backup/backup-manifest.json`;
- `records-before-backup.json` — five originals;
- `records-before-failure.json` — seven records;
- `records-after-failure.json` — empty list and seven `404` checks;
- `records-after-restore.json` — exact five-record match and two absent IDs;
- `records-after-write.json` — successful new write/read and six records;
- `recovery-results.json` — timestamps, measurements, lost records and objectives;
- `http-evidence.json` — complete API requests/responses without authorization headers;
- `commands.json` — Docker/backup/restore commands;
- `html/S1.html` through `S5.html` — browser-renderable evidence panels;
- `screenshots/S1.png` through `S5.png` — visually inspected 1440×1000 browser captures of the same evidence.

Regenerate HTML and all five screenshots with `make saas78-panels`. The implementation is `scripts/saas78_panels.py`; it uses Playwright and local HTML files, not manually edited results.

Implementation and reproduction files:

- `src/observatory/saas/backup.py`;
- `obs saas-backup` and `obs saas-restore` in `src/observatory/cli.py`;
- `scripts/saas_backup_recovery.py`;
- `scripts/saas78_panels.py`;
- `tests/saas/test_backup.py`;
- README section **Practical Works 7–8 — SaaS Backup and Recovery**.

The four focused backup tests cover exact round-trip recovery, restoration into an empty destination, overwrite protection and corruption rejection. The complete SaaS suite passed 16 tests, and the complete offline suite passed 124 tests with 89% coverage. `make progress-saas78` reports 4/4 milestones complete. No PDF has been generated by this repository workflow.

## 7. Verification History

| Run | Snapshot (UTC) | Recovery time | Loss window | Result |
|---|---|---:|---:|---|
| Initial experiment | 2026-12-03T08:07:48.439647+00:00 | 7.035 s | 0.456 s | PASS |
| Current evidence | 2026-12-07T17:59:38.621171+00:00 | 7.746 s | 0.565 s | PASS |

The detailed IDs, timestamps, hash and screenshots above belong to the current 2026-12-07 evidence set. Earlier measurements are retained only as verification history and are not mixed into the current raw evidence.
