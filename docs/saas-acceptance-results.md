# Practical Work 6 — Container Acceptance Results

- Run at: `2026-11-28T15:19:19.495839+00:00`
- Target: `http://127.0.0.1:8000` (Docker container)
- Data: synthetic tenants, projects, packages and advisories
- Overall result: **PASS**
- Authorization headers are not included in evidence.

## Expected and actual results

| Check | Expected | Actual | Result |
|---|---|---|---|
| Normal use | A and B create and read their own project/analysis | A workflow `201`, B workflow `201`; isolated lists verified | PASS |
| Tenant isolation | A rejected for B's record; B's record remains intact | A received `404`, B received `200`, intact=`True` | PASS |
| Plan limit | A stops at 2; B succeeds at 3 under its higher allowance | A count/usage=`2/2`, next status=`429`; B count/usage=`3/3` | PASS |

## HTTP request log

Complete request/response bodies and assertion details are in `artifacts/saas/acceptance-results.json`.

| Check | Tenant | Request | Expected | Actual | Result |
|---|---|---|---:|---:|---|
| Normal use | public | `GET /health` | 200 | 200 | PASS |
| Normal use | tenant-a | `GET /api/v1/me` | 200 | 200 | PASS |
| Normal use | tenant-b | `GET /api/v1/me` | 200 | 200 | PASS |
| Normal use | tenant-a | `POST /api/v1/projects` | 201 | 201 | PASS |
| Normal use | tenant-b | `POST /api/v1/projects` | 201 | 201 | PASS |
| Normal use | tenant-a | `POST /api/v1/projects/86298593f1e6478fbb31660bcd7c269d/analyses` | 201 | 201 | PASS |
| Normal use | tenant-b | `POST /api/v1/projects/e9c668cd93564277b5d06ab9ab77bb89/analyses` | 201 | 201 | PASS |
| Normal use | tenant-a | `GET /api/v1/analyses` | 200 | 200 | PASS |
| ↳ assertion | tenant-a | Tenant A list contains exactly A's first analysis | true | True | PASS |
| Normal use | tenant-b | `GET /api/v1/analyses` | 200 | 200 | PASS |
| ↳ assertion | tenant-b | Tenant B list contains exactly B's first analysis | true | True | PASS |
| ↳ assertion | tenant-b | Synthetic report contains the expected computed advisory finding | true | True | PASS |
| Tenant isolation | tenant-a | `GET /api/v1/analyses/00944c40d8424a78ac0d49547db7aebf` | 404 | 404 | PASS |
| Tenant isolation | tenant-b | `GET /api/v1/analyses/00944c40d8424a78ac0d49547db7aebf` | 200 | 200 | PASS |
| ↳ assertion | tenant-b | B's record remains byte-equivalent as JSON | true | True | PASS |
| Tenant isolation | tenant-b | `GET /api/v1/analyses` | 200 | 200 | PASS |
| ↳ assertion | tenant-b | B still has exactly one analysis after A's rejection | true | True | PASS |
| Plan limit | tenant-a | `POST /api/v1/projects/86298593f1e6478fbb31660bcd7c269d/analyses` | 201 | 201 | PASS |
| Plan limit | tenant-a | `POST /api/v1/projects/86298593f1e6478fbb31660bcd7c269d/analyses` | 429 | 429 | PASS |
| Plan limit | tenant-a | `GET /api/v1/analyses` | 200 | 200 | PASS |
| ↳ assertion | tenant-a | Rejected request leaves A with two analyses | true | True | PASS |
| Plan limit | tenant-a | `GET /api/v1/me` | 200 | 200 | PASS |
| ↳ assertion | tenant-a | Rejected request leaves A usage at two | true | True | PASS |
| ↳ assertion | tenant-a | A receives the contracted plan-limit response | true | True | PASS |
| Plan limit | tenant-b | `POST /api/v1/projects/e9c668cd93564277b5d06ab9ab77bb89/analyses` | 201 | 201 | PASS |
| Plan limit | tenant-b | `POST /api/v1/projects/e9c668cd93564277b5d06ab9ab77bb89/analyses` | 201 | 201 | PASS |
| Plan limit | tenant-b | `GET /api/v1/analyses` | 200 | 200 | PASS |
| ↳ assertion | tenant-b | B succeeds at the corresponding count of three | true | True | PASS |
| Plan limit | tenant-b | `GET /api/v1/me` | 200 | 200 | PASS |
| ↳ assertion | tenant-b | B usage is three under Team plan | true | True | PASS |
