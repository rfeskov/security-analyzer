# Test, CI и reproduction harness

## Назначение

Harness — это среда для запуска, тестирования и воспроизведения проекта. Он включает dependency lockfile, task commands, fixtures, fake APIs, CI, synthetic E2E dataset и проверку детерминированности.

Harness для инженерного фундамента, вертикального среза и deps.dev dependency graph реализован. Команды `make setup`, `make lint`, `make test`, `make e2e` и `make test-graph` работают; lockfile/security-practices/statistics harness остаётся целевым для следующих этапов.

## Базовые инструменты

- `uv` и `uv.lock` для Python dependencies;
- `pytest` для тестов;
- `respx` для подмены HTTPX requests;
- `Hypothesis` для property-based tests;
- `Ruff` и `mypy` для статических проверок;
- GitHub Actions для CI;
- Docker для чистого воспроизведения и pinned external tools;
- Makefile как единый entry point.

## Целевые команды

```bash
make setup          # uv sync --frozen
make lint           # Ruff и mypy
make test           # unit/integration/contract без сети
make test-network   # явно запускаемые real API smoke tests
make test-web       # HTML contracts и Playwright browser tests
make test-tui       # Textual Pilot и offline TUI tests
make test-remote    # Local/HTTP parity и remote TUI tests
make test-graph     # Synthetic metrics, cycles, raw integrity и offline CLI replay
make graph          # Live deps.dev resolved graph для Django 5.2.16
make reproduce-graph # Offline rebuild из latest graph snapshot
make tui            # локальный TUI для Django snapshot
make tui-remote     # TUI через API на 127.0.0.1:8000
make web            # локальная Web-витрина на 127.0.0.1:8000
make e2e            # полный synthetic example
make reproduce      # анализ сохранённого frozen snapshot
make progress       # roadmap, зависимости и evidence
make validation-prepare # repository/fix/omission review workbooks
make validation-review  # consistency review только для unlabeled rows
make validation-score   # precision, coverage и scoped enumeration recall
make clean          # генераты, но не исходные raw snapshots
```

Каждая команда должна завершаться ненулевым статусом при ошибке. Пустой или отсутствующий test suite не должен выдаваться за успешную проверку реализации.

## Отслеживание прогресса

Источник статусов — `roadmap.yaml`; проверяющий скрипт — `scripts/check_progress.py`.

```bash
make progress
```

Проверяются:

- уникальность IDs и допустимые статусы `pending/in_progress/done`;
- не более одного `in_progress`;
- существование и завершённость `depends_on`;
- отсутствие dependency cycles;
- существующий и незавершённый `next_milestone`, либо `null`, только если все milestones завершены;
- обязательные evidence-файлы для каждого `done`;
- отсутствие evidence paths за пределами project root;
- наличие generated `runtime_evidence` локально без требования включать их в чистый checkout;
- `production_gate`, обязательные `verification.required` records и `verified_at`;
- запрет завершать production gate с пустыми verification records;
- отображение `production verification N/M` для каждого production-facing milestone.

`evidence` — исходные файлы, тесты и документы, которые обязаны существовать в чистом checkout. `runtime_evidence` — produced data/reports, которые могут отсутствовать до запуска pipeline. Для завершения milestone недостаточно наличия файла: Definition of Done из плана и профильные tests также обязательны.

Production verification records содержат URLs, digests или reviewable report paths фактически выполненных проверок. Checker подтверждает только их наличие и schema, а не истинность внешних результатов. Полный список gates и acceptance criteria находится в `docs/production-readiness.md`.

Правила обновления статусов находятся в `AGENTS.md`; требования интерфейсных milestones — в `docs/interface-plan.md`.

## Структура tests

```text
tests/
├── unit/
├── contract/
├── integration/
├── e2e/
└── fixtures/
    ├── api/
    ├── git/
    ├── synthetic-study.yaml
    └── expected/
```

Fixtures не содержат токенов, Authorization headers или лишних персональных данных.

## Synthetic study fixture

Реализованный контролируемый набор:

```text
1 проект
5 GHSA records, образующих 4 canonical vulnerabilities:
├── fix до публикации
├── fix после публикации
├── unfixed/right-censored
├── fixed version без release timestamp
└── дополнительная GHSA alias для первой CVE
4 included commits от 3 identities:
├── один человек с двумя email
├── два других contributor
└── HHI = 0.375
2 дополнительных bot commit, исключаемых из metrics
2 опубликованные fixed versions
Отдельные fixtures:
├── withdrawn advisory
├── несколько affected branches реального Django
└── цикл pagination GHSA
```

Для fixture заранее рассчитываются commit counts, HHI, Top-1/Top-5, contributors-to-50%, signed deltas, censoring, observation counts и exclusions. `tests/unit/test_dependency_graph.py` отдельно задаёт graph `A → B → C` с циклом `A ↔ B`: depth равны 0/1/2, betweenness B равна 0.5, shortest vulnerable path до C равен `[A, B, C]`; также проверяются duplicate versions и partial advisory coverage.

## Unit tests

Обязательные свойства:

- HHI равен `1.0`, если вся активность принадлежит одной identity.
- Объединение identities не меняет общий commit count.
- Пустое окно даёт `undefined/null`, а не HHI `0`.
- Fixed version не включается в vulnerable range, если событие `fixed` является exclusive.
- Отрицательная delta классифицируется как `fix_before_publication`.
- Unfixed observation получает `censored=true`.
- Alias merge не создаёт независимые дубликаты уязвимости.
- Missing release timestamp не превращается в zero-day remediation.
- Cycles в dependency graph не вызывают бесконечный обход.
- Bots и merge commits меняют результат только в соответствии с config.

Property-based tests полезны для:

- version/range boundaries;
- перестановок порядка contributors;
- alias graph;
- повторного применения normalization;
- инвариантов shares `0 <= share <= 1`.

## Contract tests

Используют сохранённые реальные или вручную упрощённые API responses:

- GHSA pagination и affected packages;
- OSV aliases и GIT/ECOSYSTEM ranges;
- deps.dev release metadata и provenance;
- missing `first_patched_version`;
- withdrawn advisory;
- null timestamps;
- unexpected but valid optional fields;
- rate-limit responses.

HTTP подменяется через `respx`. Contract tests не зависят от текущего состояния внешнего API.

## Integration tests

- Создание временного Git repository с контролируемыми авторами и timestamps.
- SQLite migrations вверх и проверка схемы.
- Повторный collector run не создаёт дубликаты.
- Resume после искусственной ошибки продолжает с корректного места.
- Raw object с одинаковым content hash дедуплицируется, но collection manifest сохраняет оба события.
- Несколько affected ranges агрегируются по заданному правилу.
- Parquet output имеет ожидаемую схему.
- Анализ не обращается к сети.

## E2E tests

Реализованные сценарии запускаются через `make e2e`:

- mock GHSA/OSV/deps.dev HTTP и настоящий локальный Git clone, затем `collect → build` и resume без повторных HTTP calls;
- seeded raw snapshot, затем `obs build --config <fixture>`;
- `obs validate --config <fixture>`;
- `obs report --config <fixture>`;
- повторный build и сравнение Parquet tables;
- `obs graph`: mock deps.dev collection, resume, byte-identical offline replay по `--run-id` и отказ читать изменённый raw object.

Отдельного флага `obs collect --offline` и команды `obs analyze` в текущей версии нет. Offline reproduction начинается с уже сохранённого raw snapshot и выполняется через `build/validate/report`.

Проверяются:

- JSON Schema;
- ключевые метрики;
- observation counts;
- provenance links;
- censoring;
- exclusions;
- dataset manifest;
- отсутствие скрытых network calls.

Не следует полагаться только на побайтовый HTML snapshot: он хрупок и не доказывает корректность расчётов.

## Web browser harness

`make test-web` запускает HTML contracts и Playwright tests. Перед запуском на новой машине необходимо:

```bash
uv run --no-sync playwright install chromium
```

CI устанавливает Chromium через `playwright install --with-deps chromium`. Browser tests используют только localhost и не требуют внешней сети. Проверяются навигация, HTMX, Plotly, downloads, mobile viewport и keyboard navigation. HTMX/Plotly версии и SHA-256 задокументированы в `docs/third-party-assets.md`.

## TUI harness

`make test-tui` запускает Textual Pilot tests на synthetic snapshot. Проверяются project/vulnerability navigation, evidence focus, search, Validation, snapshot switching, CSV export, narrow terminal и отсутствие network calls у LocalReportRepository. `tests/tui/test_review_workbench.py` дополнительно проверяет сохранение только текущей review row, обязательные поля, atomic CSV update и отсутствие сети у review workbench. `tests/unit/test_manual_validation.py` и `tests/unit/test_cross_ecosystem_review.py` проверяют различие strict `ready_for_completion` и limited `ready_with_limitations`: `uncertain` допускается только с полным human review/evidence/search scope и complete metadata, при этом strict completion остаётся `false`.

`make tui` открывает реальный Django snapshot локально и не требует запущенного Web/API server.

`make test-remote` проверяет Local/HTTP parity, навигацию и CSV через живой localhost Uvicorn, retries, timeout, invalid JSON, redirect refusal и readable remote-unavailable state. Для ручного remote TUI в первом терминале запускается `make web`, во втором — `make tui-remote`.

HTTP repository и remote TUI реализованы; HTTP repository использует только GET и не преследует redirects. API token передаётся через `OBSERVATORY_API_TOKEN` и не поддерживается как CLI argument.

## Network smoke tests

Отдельная метка `network`:

- один GHSA record;
- один OSV record;
- один deps.dev version.

Обработка rate limit, retries и expected 404 проверяется offline через `respx`; в live smoke suite она специально не вызывается.

Они не входят в обязательный offline test suite и не используются для воспроизведения научных результатов.

## Детерминированность

Два запуска на одном raw snapshot должны давать одинаковые:

- нормализованные записи;
- processed tables;
- observation counts;
- statistical outputs в пределах заранее заданной численной точности;
- dataset manifest, за исключением явно nondeterministic metadata.

Проверка должна сортировать таблицы по стабильным keys перед сравнением. Timestamps запуска не включаются в content hash результата.

## CI

### Обязательный CI для каждого изменения

1. Установка по lockfile.
2. Ruff.
3. mypy.
4. Unit и contract tests.
5. Integration tests.
6. Synthetic E2E.
7. Package build.
8. Проверка установленного CLI.

Перед research release дополнительно планируются OSV-Scanner собственных dependencies и отдельная проверка generated files/secrets в diff; сейчас они не выдаются за реализованный CI-этап.

### Отдельные workflows

- Network smoke — вручную или по расписанию.
- Full reproduction — перед research release.
- Docker build — перед релизом или при изменении зависимостей.

GitHub Actions tokens получают минимальные permissions, actions закрепляются по commit SHA.

## Reproduction package

Перед исследовательским релизом проверяется сценарий на чистой машине/контейнере:

1. Получить source code на зафиксированном commit.
2. Установить dependencies по lockfile.
3. Получить dataset snapshot и manifest.
4. Проверить hashes.
5. Запустить build/analysis/report без сети.
6. Сравнить основные таблицы и результаты.

Невозможность повторить live API collection не считается нарушением воспроизводимости frozen snapshot: внешние базы изменяются. Именно поэтому raw evidence и manifests обязательны.
