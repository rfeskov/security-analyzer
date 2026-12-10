# OpenSource Security Observatory

Проектная спецификация инструмента для эмпирического анализа сопровождения, зависимостей и исправления уязвимостей в открытом программном обеспечении.

**Статус:** core, Web/TUI и 15-project pilot реализованы; deps.dev dependency graph проверен на реальном Django 5.2.16. Ручная валидация и production gates ещё не завершены. Подробности и ограничения: [текущий статус](docs/current-status.md).

## Цель

Создать воспроизводимый исследовательский инструмент, который:

- собирает сведения из Git, GitHub, GHSA, OSV, deps.dev и OpenSSF Scorecard;
- сохраняет исходные данные и происхождение каждого наблюдения;
- измеряет структуру сопровождения до публикации уязвимости;
- сопоставляет уязвимости с исправленными версиями и датами релизов;
- строит граф зависимостей и пути до компонентов с известными рисками;
- формирует исследовательский датасет, CLI/HTML-профили и статистический отчёт.

Программа является **измерительным инструментом исследования**, а не самостоятельным научным вкладом и не сканером неизвестных уязвимостей.

## Единый проект вместо отдельных вариантов

Все сценарии используют одну коллекционную, нормализационную и метрическую основу:

1. **Пакетный режим** собирает исследовательскую выборку проектов.
2. **CLI-профиль** анализирует один репозиторий или пакет.
3. **Dependency analysis** строит граф и пути до зависимостей с известными advisories.
4. **Продольные снимки** сохраняют показатели на разные моменты времени.
5. **HTML-отчёты и dashboard** визуализируют рассчитанные таблицы, не дублируя исследовательскую логику.

Подробнее: [границы продукта](docs/product-scope.md).

## Стартовые решения

| Параметр | Значение по умолчанию |
|---|---|
| Ecosystem | PyPI |
| Платформа репозиториев | GitHub |
| Архитектура | Модульный монолит |
| Хранение | Immutable raw JSON + SQLite + Parquet |
| Интерфейс MVP | CLI + JSON/HTML |
| Основная независимая переменная | HHI за 365 дней до публикации |
| Основной результат | Исправление доступно на момент публикации |
| Вторичный результат | Задержка исправления после публикации |
| Непочиненные наблюдения | Правоцензурированные, а не пропущенные или нулевые |
| Анализ | Descriptive statistics + survival analysis, без ML в MVP |
| Первый вертикальный срез | Django |
| Пилот | 10–15 проектов после проверки вертикального среза |

Эти решения являются черновыми до завершения пилота и фиксации исследовательского протокола.

## Документация

- [Текущий статус реализации и проверки](docs/current-status.md)
- [Границы продукта и пользовательские сценарии](docs/product-scope.md)
- [Архитектура, стек и целевая структура репозитория](docs/architecture.md)
- [Исследовательский протокол](docs/research-protocol.md)
- [Результаты и ограничения пилота](docs/pilot-findings.md)
- [Определения метрик и событий](docs/metric-definitions.md)
- [Модель данных и словарь сущностей](docs/data-dictionary.md)
- [Test, CI и reproduction harness](docs/testing-harness.md)
- [Протокол валидации данных и измерений](docs/validation-protocol.md)
- [Результат agent-assisted validation](docs/validation-report.md)
- [План реализации и Definition of Done](docs/implementation-plan.md)
- [Учебный multi-tenant SaaS-трек Practical Works 5–6](docs/saas-plan.md)
- [План Web-интерфейса и TUI](docs/interface-plan.md)
- [Production-readiness gates и verification records](docs/production-readiness.md)
- [Release process, SBOM и container scanning](docs/release-process.md)
- [Версии и хэши frontend assets](docs/third-party-assets.md)
- [Машинно-проверяемый roadmap](roadmap.yaml)
- [Источники данных, ограничения и связанная работа](docs/data-sources.md)
- [Dependency graph, метрики и vulnerable paths](docs/dependency-graph.md)
- [Реальный пример: Django GHSA-wvqv-fj8w-qmhm](docs/examples/django-remediation.md)

## Конфигурации

- [`configs/pypi-study.yaml`](configs/pypi-study.yaml) — черновая конфигурация исследования.
- [`configs/django-vertical-slice.yaml`](configs/django-vertical-slice.yaml) — воспроизводимый инженерный срез с одной advisory.
- [`configs/pypi-pilot.csv`](configs/pypi-pilot.csv) — инженерный вертикальный срез, а не итоговая выборка.
- [`.env.example`](.env.example) — пример переменных окружения без секретов.
- [`data/README.md`](data/README.md) — правила хранения и версионирования данных.

## Установка и проверка

```bash
make setup
make lint
make test
make e2e
make test-web
make test-tui
make test-remote
make test-graph
make progress
```

`make setup` устанавливает зависимости по `uv.lock` и явно пересобирает локальный пакет в не-editable режиме. Последующие команды используют `--no-sync`, чтобы результаты не зависели от неявного изменения окружения.

## Рабочий интерфейс

```bash
# Получить реальный Django snapshot; при наличии используется GITHUB_TOKEN
uv run --no-sync obs collect --config configs/django-vertical-slice.yaml

# Продолжить частичный snapshot после прерывания
uv run --no-sync obs collect --config configs/django-vertical-slice.yaml --resume

# Все следующие команды работают с сохранённым snapshot без сети
uv run --no-sync obs build --config configs/django-vertical-slice.yaml
uv run --no-sync obs validate --config configs/django-vertical-slice.yaml
uv run --no-sync obs report --config configs/django-vertical-slice.yaml

# Тот же offline build/validate/report одной командой
make reproduce

# Resolved dependency graph из live deps.dev API
uv run --no-sync obs graph --package pkg:pypi/django@5.2.16

# Повтор из frozen raw snapshot без сети; RUN_ID находится в JSON snapshot.run_id
uv run --no-sync obs graph --package pkg:pypi/django@5.2.16 --run-id RUN_ID

# Локальный offline TUI
make tui

# Remote TUI: в первом терминале запустите make web, во втором — эту команду
make tui-remote

# Читаемая Web-витрина и read-only API на локальной машине
make web
```

В TUI: `Enter` открывает проект/уязвимость, `/` — поиск, `f` — фильтр, `s` — snapshot, `e` — evidence, `v` — validation, `x` — CSV export, `q` — назад/выход.

Для другого API:

```bash
export OBSERVATORY_API_TOKEN="необязательный_токен"
uv run --no-sync obs tui --api https://observatory.example.org --export-dir data/reports
```

Результаты сохраняются в `data/processed` и `data/reports`; graph raw snapshots — в `data/graph/raw`. Эти каталоги игнорируются Git. Graph JSON содержит узлы, edges, depth, centrality, shortest vulnerable paths, статус покрытия и provenance. Это generic deps.dev resolution, а не lockfile конкретного приложения; подробнее в [описании модуля](docs/dependency-graph.md).

После запуска `make web` доступны:

- `http://127.0.0.1:8000/` — читаемая Web-витрина с проектами, timelines и evidence;
- `http://127.0.0.1:8000/snapshots/latest/projects` — каталог проектов с фильтрами;
- `http://127.0.0.1:8000/snapshots/latest/validation` — качество snapshot и downloads;
- `http://127.0.0.1:8000/api/docs` — Swagger;
- `http://127.0.0.1:8000/api/v1/snapshots/latest` — текущий snapshot;
- `http://127.0.0.1:8000/api/v1/snapshots/latest/projects` — проекты;
- `http://127.0.0.1:8000/api/v1/snapshots/latest/vulnerabilities/CVE-2026-15307` — пример уязвимости.

Остановка сервера — `Ctrl+C`.

Реализованы `collect`, `build`, `validate`, `report`, `graph`, read-only `web`, локальный offline `tui` и remote TUI через API. Команды `analyze`, `profile` и `dashboard` относятся к следующим этапам. Graph пока предоставляет CLI/JSON, без Web/TUI graph view.

## Отслеживание прогресса

```bash
make progress
```

Команда проверяет `roadmap.yaml`, зависимости milestones, evidence-файлы и production verification records. Требования для Web/TUI находятся в `docs/interface-plan.md`, production acceptance — в `docs/production-readiness.md`, правила обновления статусов — в `AGENTS.md`.

## Локальный multi-tenant SaaS для Practical Works 5–6

Отдельное приложение `Dependency Security SaaS` демонстрирует двухtenant workflow на synthetic data. Это не production `public_jobs` и не публичный сервис для произвольных GitHub URLs.

| Tenant | Test token | Plan | Analysis limit |
|---|---|---|---:|
| A — Northwind Retail | `test-token-a` | Community | 2 |
| B — Contoso Consulting | `test-token-b` | Team | 5 |

### Сборка, инициализация и запуск в Docker

```bash
# Собрать image из source
docker compose -f compose.saas.yaml build

# Явно создать и мигрировать SQLite и выполнить idempotent synthetic seed
docker compose -f compose.saas.yaml run --rm app \
  saas-init --database /app/data/saas.sqlite

# Запустить shared application на 127.0.0.1:8000
docker compose -f compose.saas.yaml up -d

# Проверить health и Swagger
curl --fail http://127.0.0.1:8000/health
# http://127.0.0.1:8000/api/docs
```

Приложение также выполняет migrations/seed при старте, поэтому повторный `saas-init` безопасен и не сбрасывает usage. SQLite хранится на named volume `saas-data`; контейнер работает под non-root user с read-only root filesystem.

Для чистой демонстрации можно удалить **только synthetic SaaS data** командой `docker compose -f compose.saas.yaml down -v`, затем повторить build/init/start. Эта команда удаляет volume и не используется для исследовательских snapshots.

### Requests от каждой организации

```bash
# Проверить tenant, план и usage A
curl --fail -H 'Authorization: Bearer test-token-a' \
  http://127.0.0.1:8000/api/v1/me

# Создать project A
curl --fail -X POST \
  -H 'Authorization: Bearer test-token-a' \
  -H 'Content-Type: application/json' \
  -d '{"name":"Northwind shop"}' \
  http://127.0.0.1:8000/api/v1/projects

# Те же операции B выполняются с test-token-b
curl --fail -H 'Authorization: Bearer test-token-b' \
  http://127.0.0.1:8000/api/v1/me
```

`POST /api/v1/projects/{project_id}/analyses` принимает synthetic manifest и создаёт graph report. `GET /api/v1/analyses` и `GET /api/v1/analyses/{id}` работают только с записями текущего tenant. Полный workflow с готовым manifest выполняет acceptance script:

```bash
# Против уже запущенного Docker application со свежей БД
make saas-acceptance
```

Результаты сохраняются в `artifacts/saas/acceptance-results.json` и `docs/saas-acceptance-results.md`. Проверяются normal use A/B, cross-tenant rejection, целостность записи B и лимиты 2/5. Для локального запуска без Docker: `make saas-init`, затем `make saas`. Для offline tests: `make test-saas`.

Design: `docs/saas-design.md`; технический план: `docs/saas-plan.md`; [фактические container acceptance results](docs/saas-acceptance-results.md); статусы: `make progress-saas`. Репозиторий для сдачи: [github.com/rfeskov/security-analyzer](https://github.com/rfeskov/security-analyzer).

## Practical Works 7–8 — SaaS Backup and Recovery

Эксперимент использует отдельный Docker Compose project `cc-pw78`, поэтому не удаляет данные Practical Works 5–6. Customer records хранятся в `/app/data/saas.sqlite`; отдельного customer file storage нет. Backup копируется на host в `artifacts/saas78/backup`, вне рабочего Docker volume.

```bash
# Установить locked dependencies и собрать локальный пакет
make setup

# Полный реальный Docker experiment: 5 → backup → 7 → failure → empty → restore → 5 → new write
make saas78-demo

# Заново создать HTML panels и все пять PNG screenshots из сохранённого evidence
make saas78-panels

# Остановить dedicated demo, сохранив его данные и evidence
docker compose --project-name cc-pw78 -f compose.saas.yaml stop
```

`make saas78-demo` пересоздаёт **только** dedicated `cc-pw78` environment и generated `artifacts/saas78`. Он создаёт projects `lab78-before-01`…`05`, делает consistent SQLite backup, создаёт `lab78-after-06`…`07`, проверяет семь records, удаляет рабочий volume, проверяет empty list/`404`, восстанавливает backup в clean volume и проверяет точное содержимое пяти original records. После restore создаётся и читается `lab78-after-recovery-08`.

Предустановленные цели: RTO 300 секунд, RPO 300 секунд. Actual recovery time, data loss window, два потерянных post-backup records и результаты сравнения с целями записываются в `artifacts/saas78/recovery-results.json`. Полные API outputs находятся в `artifacts/saas78`; combined report — `docs/saas-backup-recovery-report.md`.

Для полного удаления только dedicated Docker environment:

```bash
docker compose --project-name cc-pw78 -f compose.saas.yaml down --volumes
```

### Administrative backup/restore CLI

Backup использует SQLite online backup API, а не копирование live database. Restore требует остановленного application и явного `--replace` для существующей БД.

```bash
# Создать новый backup и manifest с timestamp/SHA-256
uv run --no-sync obs saas-backup \
  --database data/saas/saas.sqlite \
  --output data/saas/backups/saas-snapshot.sqlite

# Восстановить из проверенного backup после остановки приложения
uv run --no-sync obs saas-restore \
  --backup data/saas/backups/saas-snapshot.sqlite \
  --database data/saas/saas.sqlite \
  --replace
```

Offline tests: `uv run --no-sync pytest tests/saas/test_backup.py -q`. Проверка roadmap: `make progress-saas78`.

## Release artifacts

```bash
make release
```

Команда создаёт wheel/sdist, CycloneDX SBOM, pinned production requirements, OSV dependency audit и hashed release manifest в `dist/`. Для production container дополнительно требуются Docker daemon и Trivy:

```bash
make container-release
make scan-container
```

Полный процесс и требования verification records описаны в `docs/release-process.md`. Создание artifacts не отмечает production gate автоматически.

## Research pilot

Пилот использует deterministic sampling frame из reviewed PyPI advisories 2022–2025 и seed 42:

```bash
make pilot-sample   # скачивает GHSA frame и создаёт 15-project CSV
make pilot-collect  # возобновляемый сбор в data/pilot
make pilot-build    # build/validate/report из pilot raw snapshot

make check-cross-ecosystem         # все cross-ecosystem advisories + live PyPI metadata
make check-cross-ecosystem-offline # повтор из saved registry snapshots
make cross-review-prepare          # 16-row human review workbook для conflict pairs
make cross-review-score            # отдельный quality report этой заготовки
```

Выбранные package/repository mappings остаются `needs_validation` до ручной проверки. `make pilot-sample` отдельно определяет affected packages и разрешает repository candidates через PyPI metadata. Resolution report сохраняется в `data/processed/pilot-repository-resolutions.json`; отдельный cross-ecosystem batch — в `data/reports/cross-ecosystem-repository-resolutions.json`. При `registry_disagreement` или `ambiguous_repository_mapping` Git collection пропускается, а build исключает maintenance windows и commits даже при наличии legacy Git history; remediation observations сохраняются. Методология: `docs/research-protocol.md`.

## Manual validation

```bash
make validation-prepare # обновляет workbooks, сохраняя существующие labels
make validation-prepare-offline # то же из hash-checked saved PyPI metadata, без сети
make validation-review  # consistency review только для unlabeled rows
make validation-score   # precision, coverage, enumeration и upstream fix-mapping recall
```

Review workbooks находятся в `data/pilot/validation`. `fix-omission-review.csv` охватывает все eligible observations и измеряет version-level fix-mapping recall по независимому upstream audit; `review-metadata.json` фиксирует independence и adjudication. Agent-assisted labels являются preliminary и не открывают completion gate. Поля и формулы описаны в `docs/validation-protocol.md`. **Пошаговый гид для независимого reviewer:** [Independent Human Review Guide](docs/human-review-guide.md).

Дополнительно `cross-ecosystem-review.csv` содержит 16 cross-ecosystem conflict pairs с `confirmed_repository_url`, evidence leads и raw hashes. Его `cross-ecosystem-quality.json` является отдельным review report и не изменяет основной `manual_validation` completion gate.

Readiness разделён на `ready_for_completion` (все decided и exhaustive audit) и `ready_with_limitations` (все planned rows проверены человеком, включая документированные `uncertain`, с complete evidence/search scope и metadata). Limited readiness разрешает только exploratory analysis с sensitivity analysis; strict completion и recall при неполном audit не подменяются.

### Local review workbench

Вместо ручного редактирования CSV можно использовать локальный Textual workbench (без сети):

```bash
make review-repository REVIEWER_ID=reviewer-01
make review-fix REVIEWER_ID=reviewer-01
make review-omissions REVIEWER_ID=reviewer-01
make review-cross REVIEWER_ID=reviewer-01
```

По умолчанию показаны pending/uncertain и preliminary agent rows, требующие независимой проверки. `Ctrl+S` сохраняет текущее решение атомарно, `n` переходит к следующей pending row, `o` открывает лучшее human-readable evidence URL (конкретные upstream pages приоритетнее raw API JSON), `q` выходит (дважды при несохранённых drafts). Workbench не выбирает labels за reviewer, проверяет обязательные поля и version/repository consistency, а reviewer independence/adjudication в `review-metadata.json` заполняется отдельно.

## Принципы реализации

- Сначала сквозной срез `Django → advisories → fixed releases → HHI → проверяемый JSON`, затем расширение выборки.
- Ни один результат не должен существовать без источника, метода расчёта и версии extractor.
- `unknown`, `not applicable`, `not collected` и `0` — разные состояния.
- Дата GHSA не называется автоматически датой первого публичного раскрытия.
- Доступность исправления определяется по времени публикации пакета в registry, а не только по commit/tag timestamp.
- Scorecard используется как набор эвристических проверок, а не как истинный уровень безопасности.
- Нельзя запускать установку, сборку или код анализируемых репозиториев.
- Токены не сохраняются в raw data, журналах, fixtures или Git.
- Окончательный анализ выполняется скриптами, а не только интерактивными notebooks.
- Наблюдаемые связи не интерпретируются как доказанная причинность.

## Ожидаемый итоговый результат

- Работающий CLI и локальные HTML/JSON-отчёты.
- Версионированный датасет с manifest и data dictionary.
- Набор автоматических тестов и воспроизводимый synthetic example.
- Оценка полноты данных и точности автоматических сопоставлений.
- Статистические модели с размерами эффектов, доверительными интервалами и ограничениями.
- Dependency graph как расширение после стабилизации основного конвейера.
- Streamlit dashboard как необязательный интерфейс итоговой версии.
