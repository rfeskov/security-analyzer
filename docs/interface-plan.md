# План Web-интерфейса и TUI

## Статус и управление прогрессом

Этот документ описывает требования и порядок работ. **Фактические статусы хранятся только в `roadmap.yaml`**, чтобы план не расходился с реализацией.

Проверка прогресса:

```bash
make progress
```

Следующий milestone указан в `roadmap.yaml` и зеркалируется в `docs/current-status.md` и `AGENTS.md`.

## 1. Цель

Создать два интерфейса над существующим исследовательским ядром:

- Web для публикации воспроизводимых OSS security/maintenance snapshots;
- TUI для локального offline-анализа и работы с удалённым API.

Пользователь должен понимать результаты без чтения исходного JSON и без знания реализации SQLite/Parquet.

## 2. Принципы

- Web и TUI используют один read model и одинаковые presentation DTO.
- Расчёты остаются в существующем core; интерфейсы не дублируют исследовательские формулы.
- Первый production-сценарий — **read-only витрина frozen snapshots**.
- Публичный запуск анализа произвольных репозиториев — отдельный этап с авторизацией, очередью, quotas и изоляцией workers.
- Не создаётся единый «security score». Метрики показываются с определениями, coverage и ограничениями.
- Статусы обозначаются текстом, а не только цветом.
- `unknown`, `not applicable`, `not collected`, `0` и отсутствие evidence остаются разными состояниями.
- Все snapshot-dependent ресурсы адресуются через `run_id`; `latest` является только alias.

## 3. Целевая архитектура

```text
                 Существующее ядро
       collectors · build · metrics · validation
                           │
                           ▼
              Versioned SQLite / Parquet
                           │
                           ▼
                ReportQueryService
                           │
              ┌────────────┼─────────────┐
              ▼            ▼             ▼
        Local gateway   FastAPI       Export
        для offline     JSON + HTML   CSV/JSON
              │            │
              │            ├──────────────┐
              ▼            ▼              ▼
          Textual TUI   Web UI       Remote TUI
        без сервера    браузер       через API
```

### ReportQueryService

Отвечает за:

- выбор snapshot;
- проекты, уязвимости, observations и maintenance windows;
- фильтры, search, sorting и pagination;
- сравнение проектов по совместимым metric definitions;
- evidence, validation notices и exclusions;
- exports;
- преобразование persistence models в presentation DTO.

Web и TUI не обращаются к ORM напрямую.

### ReportRepository

```text
ReportRepository
├── LocalReportRepository  # SQLite/Parquet без сервера
└── HttpReportRepository   # FastAPI с обработкой ошибок и retries
```

## 4. Представление результатов

### Профиль проекта

Пользователь видит:

- пакет, репозиторий и snapshot;
- data coverage и validation notices;
- понятный remediation status;
- fixed release и publication timeline;
- HHI, Top-1, contributors-to-50%, commit/identity counts;
- affected ranges;
- evidence и ограничения;
- exports.

Пример текстового статуса:

```text
Исправление было доступно до публикации

Релиз 6.0.8        04.08.2026 15:03:35 UTC
Публикация GHSA    04.08.2026 18:31:27 UTC

За 3 ч 27 мин 52 с до публикации GHSA
```

Исходная signed delta остаётся доступной, но пользователю не показывается как основная интерпретация.

### Обязательные пояснения

- HHI является commit-activity concentration, а не release authority и не security score.
- Отсутствие advisory не означает отсутствие уязвимости.
- Ассоциация не означает причинность.
- Неподтверждённый repository mapping выделяется отдельным notice.
- Пустые данные и неприменимые метрики визуально различаются.

## 5. Web

### Стек

| Компонент | Выбор |
|---|---|
| Backend | FastAPI + Uvicorn |
| DTO | Pydantic |
| HTML | Jinja2 |
| Интерактивность | HTMX |
| Графики | Plotly |
| Стили | Собственный CSS, vendored pinned assets |
| Dependency graph на позднем этапе | Cytoscape.js |
| Web E2E | Playwright |

React/TypeScript не вводится до появления задач, которых нельзя разумно решить серверным HTML и небольшими islands of interactivity.

### Страницы MVP

#### Overview

- число проектов и уязвимостей;
- patch-at-publication distribution;
- pre/at/post-publication classes;
- censored count;
- source coverage;
- validation/exclusion summary;
- snapshot selector.

#### Projects

Таблица с search, sorting, filters и pagination:

```text
Проект | HHI | Top-1 | Уязвимости | Patch at publication | Coverage
```

Фильтры по ecosystem, classification, validation status и coverage.

#### Project details

- summary cards;
- remediation timelines;
- maintenance windows;
- vulnerabilities;
- evidence;
- validation notices;
- JSON/CSV/Parquet downloads.

#### Vulnerability details

- aliases и severity;
- affected ranges;
- все publication dates;
- fixed versions по веткам;
- earliest verified release;
- maintenance window;
- GHSA/OSV/deps.dev evidence;
- manual validation status.

#### Snapshot/validation

- run ID, config hash и versions;
- manifest;
- exclusions и missingness;
- reproduction command;
- downloads разрешённых производных файлов.

### Последующие страницы

- сравнение 2–5 проектов;
- dependency paths и path-focused graph;
- Kaplan–Meier и model results;
- sensitivity analysis;
- authenticated jobs.

### UX-требования

- responsive desktop/mobile layout;
- keyboard navigation;
- текстовые labels в дополнение к цвету;
- таблицы с headers и доступными names;
- подсказки доступны без hover;
- нет обязательной зависимости от CDN;
- нет raw email addresses в публичных views.

## 6. TUI

### Стек

Textual + Rich. Textual используется для screens, tabs, tables и keyboard navigation; Rich — для форматирования содержимого.

### Режимы

Полностью локальный:

```bash
obs tui --config configs/django-vertical-slice.yaml
```

Удалённый:

```bash
obs tui --api https://observatory.example.org
```

Локальный режим не создаёт сетевых запросов и не требует запускать FastAPI.

### Экраны

```text
[Обзор] [Проекты] [Уязвимости] [Validation] [Snapshot]
```

Project details содержит понятный remediation status, metrics, coverage и список evidence. Dependency graph на последующем этапе показывается как дерево и список путей, а не сложный ASCII-рисунок.

### Клавиши

- `/` — search;
- `f` — filters;
- `Enter` — open;
- `c` — compare;
- `e` — evidence;
- `v` — validation;
- `s` — snapshot selector;
- `x` — export;
- `q` — back/quit.

Поведение проверяется и на широком, и на узком терминале.

## 7. API v1

### Read-only resources

```text
GET /api/v1/health
GET /api/v1/snapshots
GET /api/v1/snapshots/latest
GET /api/v1/snapshots/{run_id}
GET /api/v1/snapshots/{run_id}/manifest

GET /api/v1/snapshots/{run_id}/projects
GET /api/v1/snapshots/{run_id}/projects/{project_id}
GET /api/v1/snapshots/{run_id}/projects/{project_id}/vulnerabilities
GET /api/v1/snapshots/{run_id}/vulnerabilities/{vulnerability_id}

GET /api/v1/snapshots/{run_id}/validation
GET /api/v1/snapshots/{run_id}/exclusions
GET /api/v1/snapshots/{run_id}/exports/profile.json
GET /api/v1/snapshots/{run_id}/exports/observations.csv
```

### Jobs на отдельном этапе

```text
POST   /api/v1/jobs
GET    /api/v1/jobs/{job_id}
GET    /api/v1/jobs/{job_id}/events
DELETE /api/v1/jobs/{job_id}
```

### Presentation DTO

- `SnapshotSummary`;
- `ProjectSummary` / `ProjectDetails`;
- `VulnerabilitySummary`;
- `RemediationView`;
- `MaintenanceWindowView`;
- `AffectedRangeView`;
- `EvidenceView`;
- `CoverageView`;
- `ValidationNotice`;
- `DatasetManifestView`;
- `Page[T]`.

DTO содержит исходные timestamps/deltas и человекочитаемые `display_*` поля. HTML и TUI используют одну интерпретацию статусов.

## 8. Публичный хостинг

### Read-only витрина

Минимальная инфраструктура:

```text
Caddy/HTTPS
     │
FastAPI/Uvicorn
     │
Read-only snapshot storage
```

- Только заранее собранные snapshots.
- Нет публичного `collect` и произвольных repository URLs.
- Нет авторизации для чтения публичных данных.
- SQLite на read-only volume допустим для первой версии.
- Raw Git history и contributor emails не публикуются.
- Downloads ограничиваются разрешёнными производными данными.

### Публичные jobs

Отдельная инфраструктура:

```text
Caddy
  │
FastAPI ─── PostgreSQL
  │
  └────── Redis/RQ ─── isolated workers
                          │
                    S3-compatible storage
```

- PostgreSQL для users/jobs/metadata;
- Redis/RQ для очереди;
- S3 для raw/processed artifacts;
- credentials только у workers и с минимальными правами;
- состояния `queued/running/succeeded/failed/cancelled`;
- idempotency keys и per-user/IP quotas.

### Обязательная защита

- Только `https://github.com/{owner}/{repo}` для пользовательского ввода.
- Никаких `file://`, SSH, local paths и произвольных schemes.
- Блокировка loopback/private/link-local/cloud metadata addresses, включая DNS rebinding и redirects.
- Ограничения repo size, commits, runtime, CPU, memory, disk и concurrency.
- Никакого запуска install/build/submodule code.
- Sanitized logs и отсутствие URL credentials.
- CSRF/CORS/CSP/TLS/secure headers по ролям и способу аутентификации.
- Псевдонимы contributors в публичных отчётах.

## 9. Milestones

### `interface_read_model`

**Работы:** `ReportQueryService`, presentation DTO, snapshot routing, read-only FastAPI, API contract tests.

**Definition of Done:**

- Django доступен через snapshot-scoped API;
- DTO совпадает с JSON profile по значениям;
- поддерживаются `latest` и конкретный `run_id`;
- есть pagination, 404/422 и contract tests;
- core не импортирует FastAPI/Textual.

**Проверка:** API tests + `make lint && make test`.

### `web_mvp`

**Работы:** Overview, Projects, Project details, Vulnerability details, Snapshot/validation, CSS/HTMX components и exports.

**Definition of Done:**

- пользователь читает Django без открытия JSON;
- timeline и signed delta имеют текстовую интерпретацию;
- работают filters, evidence и downloads;
- Playwright проходит проект → уязвимость → evidence;
- есть mobile и keyboard checks.

### `tui_mvp`

**Работы:** LocalReportRepository, основные screens, keyboard navigation, offline export.

**Definition of Done:**

- `obs tui --config ...` работает без сети;
- отображаются те же DTO, что в API;
- Textual Pilot покрывает основную навигацию;
- узкий терминал не ломает ключевой статус.

### `remote_tui`

**Работы:** HttpReportRepository, snapshot selection, API errors/timeouts.

**Definition of Done:**

- одинаковый snapshot даёт одинаковое содержание в Web, local TUI и remote TUI;
- ошибки API понятны пользователю;
- secrets не попадают в terminal logs.

### `public_read_only`

Перед этим milestone должны быть завершены `release_engineering`, `snapshot_lifecycle`, `security_privacy_hardening`, `operations_readiness` и `performance_reliability`. Их Definition of Done и обязательные verification records определены в `docs/production-readiness.md`.

**Работы:** production Docker, Caddy/HTTPS, health/readiness, immutable snapshot publishing, backup/restore.

**Definition of Done:**

- frozen dataset доступен по HTTPS;
- публично нет write/jobs endpoints;
- нет raw emails/secrets;
- restore проверен;
- доступен deployment runbook;
- заполнены `public_https_smoke_test`, `public_write_endpoints_disabled_test`, `public_privacy_review`, `backup_restore_test`, `rollback_test` и `verified_at` в roadmap verification records.

### `public_jobs`

**Работы:** auth, PostgreSQL, Redis/RQ, isolated workers, S3, quotas, job lifecycle.

**Definition of Done:**

- авторизованный пользователь создаёт job и получает snapshot;
- URL validation и resource limits проверены атакующими тестами;
- повторный idempotency key не создаёт дубликат;
- логи и artifacts не содержат secrets;
- заполнены authentication, quota/abuse, SSRF, worker isolation, job recovery и `verified_at` records из `docs/production-readiness.md`.

### `research_ui`

**Работы:** project comparison, dependency views, statistical plots и model metadata после готовности соответствующих core milestones.

**Definition of Done:**

- сравниваются только совместимые metric definitions;
- plots содержат sample sizes, CI и limitations;
- нет причинных формулировок без соответствующего design.

## 10. Проверка интерфейсов

### API

- OpenAPI/JSON Schema contracts;
- snapshot isolation;
- pagination/filtering;
- 404/409/422;
- отсутствие email/secrets в публичных DTO.

### Web

- Playwright E2E;
- текстовая интерпретация pre/post-publication;
- mobile viewport;
- keyboard/accessibility checks;
- exports.

### TUI

- Textual `run_test()`/Pilot;
- local/HTTP repository;
- offline без сети;
- узкий терминал;
- API errors и missing snapshots.

### Production

- health/readiness;
- CSP/CORS/TLS;
- rate limits;
- sanitized logs;
- backup/restore;
- read-only load test и отдельный jobs load test.

## 11. Первый интерфейсный релиз

Минимальный законченный результат:

1. `interface_read_model`;
2. `web_mvp`;
3. `tui_mvp`;
4. `remote_tui`;
5. `public_read_only`.

`public_jobs`, dependency graph и statistical UI не должны задерживать этот релиз, если они явно остаются в roadmap как последующие этапы.
