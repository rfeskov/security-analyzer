# Текущий статус реализации

## Что реализовано

### Инженерный фундамент

- Python 3.12 package с src layout и console entry point `obs`.
- Зависимости зафиксированы в `uv.lock`.
- Ruff, mypy, pytest, coverage и GitHub Actions CI.
- Не-editable установка с явной пересборкой локального пакета; последующие команды используют `--no-sync`.
- Dockerfile и `.dockerignore`.
- Pydantic-конфигурация и CSV sample с fingerprint конфигурации и выборки.
- `AGENTS.md` с правилами разработки и исследовательскими инвариантами.
- `roadmap.yaml` и `scripts/check_progress.py`: статусы, зависимости, evidence и production verification records проверяются через `make progress`.
- Production-readiness gates: release engineering, snapshot lifecycle, security/privacy, operations, reliability и final public acceptance задокументированы в `docs/production-readiness.md`.
- План Web/TUI и публичного хостинга: `docs/interface-plan.md`.

### Snapshot и база данных

- Content-addressed raw storage с SHA-256, source URL, timestamps и collection manifests.
- Resume текущего snapshot и отказ продолжать snapshot с изменёнными config/sample.
- Sanitization чувствительных query parameters в source URLs.
- SQLite, SQLAlchemy и Alembic initial migration.
- Атомарная замена нормализованной базы после успешного build.
- Stable IDs и evidence links для производных записей.
- Parquet tables: `commits`, `project_windows`, `fix_observations`.
- Dataset manifest с hashes, row counts, run ID и версиями.

### Коллекторы

- GHSA по отдельным IDs и package query с cursor pagination.
- OSV records и aliases.
- deps.dev release metadata и registry timestamps.
- Git history через `--no-checkout`, без submodule и запуска кода проекта.
- Retries для transient failures и ожидание GitHub rate-limit reset с настраиваемым верхним пределом.
- GitHub token передаётся только на `api.github.com`; на OSV и deps.dev Authorization header не отправляется.

### Dependency graph — завершён

- `obs graph --package pkg:pypi/name@version` получает deps.dev resolved graph и отдельные `GetVersion` advisory keys для каждой unique version.
- Immutable graph snapshots в `data/graph/raw` содержат URL, timestamps, HTTP status, API version и SHA-256; `--resume` избегает повторных запросов, `--run-id` выполняет offline rebuild с hash verification.
- JSON различает root/dependency advisories, сохраняет nodes/edges/requirements, shortest vulnerable paths, depth, reachability и normalized directed betweenness centrality.
- Duplicate versions, cycles, graph errors и missing version metadata обрабатываются явно; partial resolution/coverage не выдаётся за complete.
- Live Django 5.2.16 snapshot `20261127T095057-3c151a0d3206`: 3 nodes, 2 direct dependencies, 0 transitive, 4 root advisory keys, 0 dependency advisory keys, status `complete`.
- Определения и ограничения: `docs/dependency-graph.md`. Lockfile parser, OSV-Scanner и graph Web/TUI ещё не реализованы.

### Локальный учебный SaaS — реализован, не production

- Отдельное FastAPI application `obs saas` с собственной SQLite database и Alembic migration; исследовательская read-only витрина не изменена.
- Два synthetic tenants: Northwind Retail (Community, 2 analyses) и Contoso Consulting (Team, 5 analyses).
- Tenant определяется только по hashed Bearer test token; projects/analyses/usage имеют tenant association, cross-tenant reads и analysis creation для чужого project отклоняются.
- Synthetic manifest проходит через существующий graph engine: API сохраняет реально рассчитанные metrics и vulnerable paths без внешней сети.
- Conditional atomic usage update и analysis insert выполняются в одной транзакции; boundary, invalid input, rollback и concurrent limits проверены.
- `Dockerfile.saas` и `compose.saas.yaml` собирают/запускают приложение под UID 999 с read-only rootfs и writable data volume.
- Реальный HTTP container acceptance завершён с overall PASS: normal A/B, isolation с неизменной записью B, A limit 2 и B success при count 3. Evidence: `docs/saas-acceptance-results.md`, `artifacts/saas/`.
- Design и инструкции: `docs/saas-design.md`, `docs/saas-plan.md`, `README.md`. Это локальный Practical Works 5–6 prototype, не production `public_jobs`. Все шесть SaaS milestones завершены; source и evidence опубликованы в `https://github.com/rfeskov/security-analyzer`.

### Метрики и отчёты

- HHI, Top-1, Top-5, active contributors и contributors-to-50%.
- Rolling exposure window до publication.
- Bot filtering, merge policy и configured identity aliases.
- GHSA/OSV affected ranges и multiple fixed branches.
- Earliest verified fixed release.
- Классификация `fix_before_publication`, `fix_at_publication`, `fix_after_publication`, `fixed_release_time_unknown`, `no_fixed_release_observed` и `publication_time_unknown`.
- Patch-at-publication, post-publication event и right censoring.
- JSON profile с evidence и coverage.
- Validation report с ошибками целостности и предупреждениями о качестве/provenance.

### Read model и API v1

- `ReportQueryService` как общий источник project/vulnerability/remediation/evidence/coverage views и exports.
- Существующий `obs report` использует тот же service, поэтому JSON profile и API используют один read model.
- Presentation DTO с исходными timestamps/deltas и человекочитаемыми `display_status`/`display_delta`.
- Snapshot-scoped read-only FastAPI: snapshots, manifest, projects, vulnerabilities, validation, exclusions и exports.
- `latest` alias, pagination, filters, 404/409/422 и OpenAPI/Swagger.
- `obs web --config ...` запускает Uvicorn без write/jobs endpoints.
- Read-only SQLite sessions; API requests не изменяют database file.

### Web MVP

- Server-rendered HTML через Jinja2; HTMX filters и локальные Plotly charts без обязательного CDN.
- Overview с metrics, classification chart, coverage и project catalog.
- Projects с search, filters, pagination и HTMX partial updates.
- Project details с coverage, remediation statuses и maintenance metrics.
- Vulnerability details с понятным статусом, timeline, affected ranges, maintenance window и evidence.
- Snapshot/validation с manifest, warnings, exclusions и JSON/CSV/Parquet downloads.
- Адаптивный CSS, keyboard navigation, текстовые статусы и отдельные HTML error pages.
- HTML и Playwright tests, включая реальный browser navigation, downloads, mobile viewport и Plotly rendering.
- Templates/static включены в wheel; версии и hashes vendored assets зафиксированы в `docs/third-party-assets.md`.

### Local TUI MVP

- `ReportRepository` protocol и `LocalReportRepository` поверх общего `ReportQueryService`.
- Textual screens: Overview, Projects, Vulnerabilities, Validation и Snapshot.
- Project/Vulnerability detail screens с timeline, maintenance metrics, affected ranges и evidence.
- Keyboard navigation: search, filters, snapshot switching, evidence, validation, back/quit и CSV export.
- Полностью offline режим: локальный TUI не создаёт HTTP requests.
- Textual Pilot tests для навигации, exports, Validation, snapshot switching и узкого терминала.
- `obs tui --config ...`, `make tui` и `make test-tui`.

### Remote TUI

- `HttpReportRepository` реализует тот же repository interface через API v1.
- Local/HTTP parity для snapshots, manifest, overview, projects, vulnerabilities, validation, exclusions и CSV.
- `obs tui --api ...` взаимоисключаемо с `--config`; remote export directory настраивается отдельно.
- Токен передаётся через `OBSERVATORY_API_TOKEN`, только на origin API; redirects не преследуются.
- Retry/backoff для transient failures, timeout/5xx/404/409/422 и invalid-response handling.
- Недоступный API показывает читаемый error state вместо падения Textual app.
- `make tui-remote` и `make test-remote`.

### Release engineering — в работе

- Production Dockerfile переведён на multi-stage build и non-root пользователя `observatory`; добавлены healthcheck, OCI labels и read-only Web entrypoint.
- Добавлены Apache-2.0 LICENSE и CHANGELOG.
- `make release` успешно создаёт wheel/sdist, CycloneDX 1.5 SBOM, pinned production requirements, OSV dependency audit и hashed release manifest.
- `pip-audit` сообщил `No known vulnerabilities found` для текущего production export.
- Release manifest исключает secrets/generated data и содержит SHA-256 artifacts и source tree.
- Production image успешно собран на Python 3.12.16 / Debian 13.8 с digest-pinned base/uv/scanner images; runtime UID 999, package-data и read-only data-mount smoke прошли.
- Сохранённый image digest и container smoke относятся к source tree до dependency-graph изменений. Они не являются verification текущего graph/SaaS-enabled source; перед следующим release нужны rebuild, smoke и оба container scans.
- `dist/container-smoke.json` подтверждает health, Web UI, Django API и read-only mount.
- Полный Trivy report сохраняет 53 high unfixed findings по 21 OS package, critical findings нет; fixable high/critical findings после патча `libzstd1` — 0. Residual risk задокументирован в `docs/security-unfixed-findings.md`.
- `container_image_digest`, fixable container scan и unfixed review записаны в roadmap; genuine remote `ci_run_url` отсутствует, а graph/SaaS-enabled source требует нового container rebuild/smoke/scans.
- CI workflow теперь также строит/smoke-tests container, сканирует его Trivy и загружает release artifacts, но удалённый CI run ещё не выполнялся.
- Полный процесс: `docs/release-process.md`.

### Research pilot — завершён

- Сформирован sampling frame до анализа remediation outcomes: 925 eligible package/repository pairs из 3313 reviewed PyPI advisories, 34 raw GHSA pages.
- Реализован deterministic ranking SHA-256 с seed 42; первые 15 pairs зафиксированы в `configs/pypi-pilot-projects.csv`.
- Выбранный список не основан на popularity, размере проекта или remediation result.
- Raw selection provenance: `data/raw/pilot-sampling/manifest.json`; полный ranked frame: `data/processed/pilot-sampling-frame.json`.
- Pilot storage изолирован от Django vertical slice в `data/pilot`.
- GHSA source mappings остаются `needs_validation`; пилот измеряет coverage и mapping problems, а не выдаёт их за подтверждённые источники.
- Методология зафиксирована в `docs/research-protocol.md`, selection tool — `scripts/build_pilot_sample.py`.
- Pilot snapshot `20261125T210644-0e0ae0c176b0`: 118 canonical vulnerabilities, 117 observations/windows, 76 fixed release timestamps и 16 censored observations.
- Validation: 0 integrity errors; deterministic Parquet rebuild пройден; все 117 maintenance windows независимо пересчитаны без mismatches.
- Plone содержит 78/117 observations; только один fix-after-publication event. Пилот не поддерживает содержательную Cox/AFT модель и не используется для confirmatory claims.
- Покрытие и ограничения: `docs/pilot-findings.md`, `data/pilot/reports/coverage-summary.json`, `data/pilot/reports/independent-window-check.json`.

### Manual validation — приостановлено на независимой проверке

- Подготовлены review workbooks для 15 repository mappings, 45 remediation observations и 15 omission audits.
- Реализованы deterministic balanced selection, сохранение labels по `review_id`, precision/coverage scoring и явно ограниченный GHSA enumeration recall.
- Preliminary agent review repository mappings: 13 `correct`, 1 `incorrect` (Paramiko → russh), 1 `uncertain` (SlixMPP fork); это не независимое человеческое подтверждение.
- Paramiko maintenance metrics из `warp-tech/russh` нельзя интерпретировать как метрики Paramiko; соответствующий mapping требует исправления/исключения.
- 40/45 fix-mapping rows source-consistent; 5 unfixed rows остаются `uncertain`, а не удаляются и не считаются подтверждённо неисправленными.
- Corrected GHSA omission audit: 101 expected, 0 missing; 17 unexpected IDs сохранены для последующего provenance review.
- Workflow и ограничения: `docs/validation-protocol.md`; отчёты: `docs/validation-report.md`, `data/pilot/validation/quality-report.json`.
- Milestone не завершён: требуются независимое человеческое подтверждение, adjudication SlixMPP fork/Paramiko mapping и exhaustive upstream fix omission audit. Agent review не считается таким подтверждением; fix-mapping recall остаётся `null`.

## Автоматическая проверка

Последний локальный прогон:

```text
make lint: Ruff, format check и mypy — успешно
make test: 112 offline tests — успешно
make e2e: 4 tests — успешно
Coverage: 89%
Wheel: собран, CLI и Alembic migrations включены
```

Проверяются:

- расчёты на synthetic fixture;
- pre/post-publication и censored observations;
- missing release timestamps;
- alias merge и withdrawn advisories;
- GHSA pagination и resume;
- mock HTTP APIs и настоящий локальный Git clone;
- отсутствие GitHub token в запросах к другим хостам;
- повторный build и сравнение Parquet tables;
- миграции и dataset manifest;
- OpenAPI schema, snapshot routing, pagination и API errors;
- DTO/display values и соответствие exports существующему JSON profile;
- отсутствие contributor emails в API/CSV;
- отсутствие изменений SQLite после read-only API requests;
- HTML contracts, HTMX partials и readable error pages;
- Playwright: проект → уязвимость → evidence, HTMX filters, Plotly, Parquet download, mobile layout и keyboard navigation;
- Textual Pilot: project/vulnerability navigation, evidence focus, search, Validation, snapshot switching, CSV export и narrow terminal;
- отсутствие network calls в local TUI;
- Local/HTTP repository parity и remote TUI navigation/export через живой Uvicorn;
- HTTP retries, timeout, invalid JSON, redirect refusal и readable remote-unavailable state;
- CLI validation взаимоисключающих `--config`/`--api`;
- dependency graph: известные depths/centrality, cycles, duplicate versions, root/dependency advisories, partial coverage, resume, byte-identical offline replay и raw tamper detection;
- реальный Django graph: live collection и offline replay с blocked proxy; depths дополнительно проверены независимым BFS из raw edges.

Network tests выделены маркером `network` и не входят в обычный offline suite.

## Реальный Django snapshot

Конфигурация: `configs/django-vertical-slice.yaml`.

Collection run:

```text
20261124T110130-f6d602e24d3f
```

Получены один GHSA record, один OSV record, два deps.dev fixed releases и Git history. Raw snapshot содержит пять objects; processed `commits.parquet` содержит 1416 строк.

Для `GHSA-wvqv-fj8w-qmhm / CVE-2026-15307` получено:

```text
Affected fixed versions:       5.2.17 и 6.0.8
Earliest verified release:     6.0.8
Fixed release timestamp:       2026-08-04T15:03:35Z
GHSA publication timestamp:    2026-08-04T18:31:27Z
Signed delta:                  -12 472 секунды
Classification:                fix_before_publication
Patch available at publication: true
```

Maintenance window за 365 дней до GHSA publication:

```text
Included commits:       1082
Active identities:      228
HHI:                    0.07441719824655513
Top-1 share:            0.23197781885397412
Top-5 share:            0.4621072088724584
Contributors-to-50%:    7
```

HHI и commit counts были независимо пересчитаны из `data/processed/commits.parquet`. Повторный `make reproduce` дал идентичные Parquet tables.

Validation:

```text
0 errors
3 warnings:
├── repository mapping имеет needs_validation
├── 5.2.17 repository relation = UNVERIFIED_METADATA
└── 6.0.8 repository relation = UNVERIFIED_METADATA
```

Локальные результаты находятся в:

- `data/reports/profile.json`;
- `data/reports/validation.json`;
- `data/processed/dataset-manifest.json`.

Dependency graph результаты находятся в `data/reports/django-dependency-graph.json` и `data/graph/raw/manifests/20261127T095057-3c151a0d3206.jsonl`; воспроизведение: `make reproduce-graph`.

## Проверка API на Django

Выполнен запуск:

```bash
uv run --no-sync obs web --config configs/django-vertical-slice.yaml \
  --host 127.0.0.1 --port 8765
```

Через реальный HTTP запущенного Uvicorn проверены health, latest snapshot, project details, vulnerability details, validation и Swagger. Получено:

```text
fixed_version:  6.0.8
display_status: Исправление было доступно до публикации
display_delta:  За 3 ч 27 мин 52 с до публикации GHSA
HHI:            0.07441719824655513
errors:         0
warnings:       3
```

Результат smoke test сохранён в `data/reports/api-smoke.json`. После проверки сервер был остановлен.

## Проверка Web UI

Реальный Django snapshot открыт в Chromium через `make web`. Проверено:

- Overview с отрисованным Plotly chart;
- переход в Django project и отображение remediation status;
- Vulnerability timeline со строкой `За 3 ч 27 мин 52 с до публикации GHSA`;
- HHI `0.07441719824655513`;
- mobile viewport 390 px без horizontal overflow;
- отсутствие JavaScript errors.

Сохранены:

- `data/reports/web-overview.png`;
- `data/reports/web-vulnerability.png`;
- `data/reports/web-mobile.png`;
- `data/reports/web-smoke.json`.

Скриншоты визуально проверены, сервер остановлен.

## Проверка TUI

Реальный Django snapshot открыт через `ObservatoryApp` и LocalReportRepository в Textual Pilot:

- Overview содержит один проект и актуальный run ID;
- Project → Vulnerability navigation работает клавишами;
- Vulnerability содержит `Исправление было доступно до публикации` и `За 3 ч 27 мин 52 с до публикации GHSA`;
- Maintenance window содержит HHI `0.07441719824655513`;
- CSV export содержит одну observation;
- экранные SVG/PNG snapshots визуально проверены.

Сохранены `data/reports/tui-overview.png`, `data/reports/tui-vulnerability.png`, `data/reports/tui-smoke.json` и `data/reports/tui-observations.csv`.

## Проверка Remote TUI

На реальном Django snapshot запущен `make web`, затем TUI использовал `HttpReportRepository` через HTTP:

- Local и Remote Project/Vulnerability DTO совпали полностью;
- remote Overview содержит один проект и актуальный run ID;
- Project → Vulnerability navigation работает;
- статус и дельта совпадают с local TUI;
- HHI равен `0.07441719824655513`;
- remote CSV export содержит одну observation;
- экранные snapshots визуально проверены.

Сохранены `data/reports/remote-tui-overview.png`, `data/reports/remote-tui-vulnerability.png`, `data/reports/remote-tui-smoke.json` и `data/reports/remote-tui-observations.csv`. API server после проверки остановлен.

## Границы проверки

- Это один инженерный пример, а не исследовательская выборка и не статистический вывод о Django или OSS.
- Значения source timestamps и earliest release проверены по raw evidence. Repository mapping и affected ranges остаются с исследовательским статусом `needs_validation`/`unvalidated` до независимой разметки.
- HHI зависит от принятой identity/bot/merge policy и не измеряет release authority.
- Production container собран, smoke-tested и отсканирован; full/fixable reports и image digest сохранены. Удалённый CI run по-прежнему не выполнялся, поэтому release gate не завершён.
- CI workflow создан, но удалённый запуск не выполнялся; локально выполнены те же основные команды.
- Текущая директория является Git repository с remote `github` (`git@github.com:rfeskov/security-analyzer.git`); сохранённый release manifest был создан до Git initialization, поэтому его `source_code_commit` равен `null`.

## Что ещё не реализовано

- Scorecard collector и исторические security-practice snapshots.
- Lockfile parser, OSV-Scanner integration, graph dataset tables и graph Web/TUI.
- Статистические модели, Kaplan–Meier, Cox/AFT и robustness reports.
- Команды `analyze`, `profile` и `dashboard`.
- Production gates: release engineering, immutable snapshot lifecycle, security/privacy, operations и performance/reliability.
- Публичный read-only хостинг с HTTPS, immutable publishing и backup/restore после завершения production gates.
- Независимое human confirmation, fork/mapping adjudication и exhaustive upstream fix omission audit; agent-only labels не закрывают manual validation.

## Следующий этап

`dependency_graph` завершён: deps.dev resolved graph, provenance, shortest vulnerable paths и offline replay проверены на synthetic и реальном Django snapshot. Следующий незавершённый milestone — `manual_validation`; он остаётся `pending` до независимого human review, fork/mapping adjudication и fix omission audit. Confirmatory analysis запрещён. `release_engineering` приостановлен: отсутствует genuine remote CI run, а graph/SaaS-enabled source требует нового container rebuild/smoke/scans. Production gates не обходятся. Пилотные выводы: `docs/pilot-findings.md`.

Пилотная выборка остаётся независимым core-направлением. Перед массовым сбором необходимо сформировать sampling frame по протоколу, расширить pilot CSV, измерить coverage и проверить ambiguous mappings. Статусы всех направлений отслеживаются через `make progress` и `roadmap.yaml`.
