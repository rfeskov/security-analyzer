# Архитектура и технологический стек

## Архитектурный стиль

Выбирается **модульный монолит**. Коллекторы и аналитические компоненты разделены интерфейсами, но работают в одном приложении. Микросервисы, очереди и отдельный backend не нужны до появления независимого сетевого сервиса.

## Поток данных

```text
                    research.yaml
                         │
                         ▼
┌─────────────────────────────────────────────────┐
│                Collection layer                 │
│ Git │ GitHub │ GHSA │ OSV │ deps.dev │ Scorecard│
└────────────────────────┬────────────────────────┘
                         ▼
┌─────────────────────────────────────────────────┐
│              Immutable raw storage              │
│ response.json │ source URL │ timestamp │ SHA-256│
└────────────────────────┬────────────────────────┘
                         ▼
┌─────────────────────────────────────────────────┐
│          Normalization and correlation          │
│ purl │ aliases │ versions │ authors │ branches  │
└────────────────────────┬────────────────────────┘
                         ▼
┌─────────────────────────────────────────────────┐
│                     SQLite                      │
│ projects │ vulnerabilities │ releases │ evidence│
│ contributors │ observations │ dependencies      │
└───────────────┬─────────────────────┬───────────┘
                ▼                     ▼
┌─────────────────────────┐ ┌─────────────────────┐
│     Metrics engine      │ │  Dependency graph   │
│ maintenance             │ │ centrality          │
│ remediation             │ │ vulnerable paths    │
│ security practices      │ │ maintenance risk    │
└───────────────┬─────────┘ └──────────┬──────────┘
                └──────────┬───────────┘
                           ▼
                 Parquet analysis tables
                           │
             ┌─────────────┼──────────────┐
             ▼             ▼              ▼
         Statistical    CLI profile     Dashboard
          analysis      HTML/JSON       and reports
```

## Компоненты

### Collectors

Каждый collector:

- имеет явные timeouts и ограниченные retries;
- поддерживает pagination и resume;
- сохраняет сырой ответ до нормализации;
- не записывает секреты в URL или логи;
- сохраняет `source_url`, `retrieved_at`, HTTP metadata и SHA-256;
- отличает `not found`, `not supported`, `rate limited` и пустой результат.

### Raw storage

Raw objects являются append-only. Повторный сбор создаёт новый snapshot, а не переписывает старые доказательства.

Предлагаемая адресация:

```text
data/raw/<source>/<retrieval-date>/<sha256>.json
data/raw/manifests/<collection-run-id>.json
```

### Normalization

Отвечает за:

- Package URL и canonical package names;
- CVE/GHSA/OSV aliases;
- affected ranges и fixed versions;
- registry releases;
- contributor identities и bots;
- связь package–repository с provenance;
- явные exclusion reasons.

### Metrics and analysis

Метрики реализуются как детерминированные функции над нормализованными записями. Статистический анализ читает versioned Parquet tables и не обращается к внешним API.

### Presentation

CLI, HTML и Streamlit используют уже рассчитанные таблицы. В presentation layer не должно быть отдельных версий исследовательских формул.

## Стек

| Область | Выбор | Назначение |
|---|---|---|
| Язык | Python 3.12 | Data science и статистическая экосистема |
| Зависимости | uv, uv.lock | Воспроизводимая установка |
| CLI | Typer | Пакетные и однопроектные команды |
| HTTP | HTTPX, Tenacity | Timeouts, retries, backoff |
| Схемы | Pydantic | Конфигурация и граничная валидация |
| Git | Git CLI через wrapper | Commit history без лишних API-запросов |
| БД | SQLite, SQLAlchemy, Alembic | Нормализованные данные и миграции |
| Аналитика | DuckDB, Parquet, PyArrow | Воспроизводимые analytical tables |
| DataFrame | pandas | Metrics и dataset preparation |
| PyPI versions | packaging, packageurl-python | PEP 440 и Package URL |
| Статистика | SciPy, statsmodels, lifelines | Описательный анализ, регрессии, survival |
| Граф | NetworkX | Paths, components, centrality |
| Отчёты | Plotly, Jinja2 | HTML без отдельного frontend |
| Dashboard | Streamlit, поздний этап | Локальный интерфейс |
| Сканирование | OSV-Scanner, pinned version | Готовое сопоставление dependencies и OSV |
| Тесты | pytest, respx, Hypothesis | Unit, contract и property tests |
| Качество | Ruff, mypy | Линтинг, форматирование, типы |
| CI | GitHub Actions | Проверка изменений |
| Web UI | FastAPI, Jinja2, HTMX, Plotly | Server-rendered pages, filters и charts |
| TUI | Textual, Rich | Локальный offline и remote terminal UI через API v1 |
| Контейнер | Docker | Чистое воспроизведение и внешние tools |

## Что не добавлять на старте

- PostgreSQL — до многопользовательского сервиса.
- React — до необходимости сложного frontend; read-only FastAPI уже используется для API v1.
- DVC — пока достаточно manifests и hashes; пересмотреть при росте данных.
- Jupyter как единственный analysis entry point — финальный анализ должен быть скриптовым.
- Docker Compose — пока нет отдельных сервисов.

## Целевая структура репозитория

```text
security-analyzer/
├── pyproject.toml
├── uv.lock
├── README.md
├── Makefile
├── Dockerfile
├── .env.example
├── .gitignore
├── configs/
│   ├── pypi-study.yaml
│   ├── pypi-pilot.csv
│   └── django-vertical-slice.yaml
├── docs/
│   ├── product-scope.md
│   ├── architecture.md
│   ├── research-protocol.md
│   ├── data-dictionary.md
│   ├── metric-definitions.md
│   ├── validation-protocol.md
│   ├── testing-harness.md
│   ├── implementation-plan.md
│   └── data-sources.md
├── src/observatory/
│   ├── cli.py
│   ├── config.py
│   ├── schemas.py
│   ├── build.py
│   ├── reports.py
│   ├── validation.py
│   ├── collectors/
│   ├── storage/
│   ├── normalization/
│   ├── metrics/
│   ├── api/
│   ├── presentation/
│   ├── query/
│   ├── repositories/
│   ├── tui/
│   └── web/
├── tests/
│   ├── unit/
│   ├── contract/
│   ├── integration/
│   ├── e2e/
│   └── fixtures/
└── data/
    └── README.md
```

Показана текущая основная структура. Новые `analysis`, `reports/dashboard` и другие модули будут добавляться вместе с функциональностью, а не как пустые каталоги.

## CLI

Реализовано:

```bash
obs collect --config configs/django-vertical-slice.yaml --resume
obs build --config configs/django-vertical-slice.yaml
obs validate --config configs/django-vertical-slice.yaml
obs report --config configs/django-vertical-slice.yaml
obs web --config configs/django-vertical-slice.yaml --host 127.0.0.1 --port 8000
obs tui --config configs/django-vertical-slice.yaml
obs tui --api http://127.0.0.1:8000
```

`collect` получает данные, `build` создаёт нормализованные и метрические таблицы только из snapshot, `validate` проверяет их, `report` формирует JSON через общий `ReportQueryService`, `web` запускает HTML Web-витрину и read-only API v1, `tui` открывает локальный offline Textual UI или использует `HttpReportRepository` с `--api`. `analyze`, `profile`, `graph` и `dashboard` относятся к следующим этапам.

## Безопасность инструмента

- Не выполнять `pip install`, `npm install`, build scripts или arbitrary code из исследуемых проектов.
- Не инициализировать submodules автоматически.
- subprocess вызывается списком аргументов без shell interpolation.
- Внешние scanners закрепляются по версии и проверяются по checksum/provenance, где доступно.
- GitHub token должен иметь минимально необходимые права на публичные данные.
- Raw responses проверяются на наличие Authorization headers и query secrets перед сохранением.
- Network smoke tests отделены от обычного CI.
