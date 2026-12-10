# План реализации

## Текущий статус

- **Этап 0:** research protocol и deterministic pilot sampling зафиксированы; пилот ограничивает дальнейший sample size и применимость статистических моделей.
- **Этап 1:** выполнен и проверен командами `make setup`, `make lint`, `make test`.
- **Этап 2:** конвейер и реальный Django snapshot реализованы; offline reproduction и независимый пересчёт HHI пройдены. Repository mappings и ручная исследовательская разметка остаются открытой validation-задачей.
- **Этап 3:** пилот из 15 проектов завершён; coverage, missingness, exclusions и ограничения выборки измерены.
- **Этап 4:** resolved deps.dev graph, graph metrics и shortest vulnerable paths завершены. Lockfile parser, OSV-Scanner и интеграция graph в общий dataset остаются отдельной незавершённой работой.
- **Этап 5:** `manual_validation` находится `in_progress`; statistical models и robustness reports не начаты и заблокированы до завершения validation. `ready_with_limitations` допускает exploratory analysis с sensitivity analysis после полного human review и complete metadata, но не заменяет strict completion.
- **Этап 6:** не начат.

Фактические результаты и ограничения: [current-status.md](current-status.md). Web/TUI и публичный хостинг планируются отдельно по [interface-plan.md](interface-plan.md); production acceptance и verification records — по [production-readiness.md](production-readiness.md); актуальные статусы всех направлений — в `roadmap.yaml`.

## Основной принцип

Сначала создаётся сквозная цепочка:

```text
Django → advisories → fixed releases → HHI → проверяемый JSON profile
```

Только после её ручной проверки расширяются выборка, dependency analysis, статистика и dashboard. Каркас из пустых модулей работающим этапом не считается.

## Этап 0. Исследовательский протокол

### Задачи

- Уточнить целевую популяцию и observation window.
- Зафиксировать primary disclosure source.
- Определить fixed release и multiple-branch aggregation.
- Зафиксировать primary HHI window и commit rules.
- Определить primary/secondary outcomes.
- Подготовить sampling и validation procedures.

### Definition of Done

- [Research protocol](research-protocol.md) больше не содержит критических неопределённостей для MVP.
- Конфигурация отражает протокол.
- Правила не выбираются по итоговым p-values.

## Этап 1. Инженерный фундамент

### Задачи

- Создать `pyproject.toml`, lockfile и src layout.
- Настроить Typer CLI.
- Настроить Ruff, mypy, pytest и CI.
- Реализовать config loading и Pydantic schemas.
- Реализовать immutable raw storage.
- Настроить SQLite, SQLAlchemy и Alembic.
- Добавить safe environment/token handling.
- Добавить первый failing→passing E2E skeleton на synthetic fixture.

### Definition of Done

- `make setup`, `make lint`, `make test` работают на чистом клоне.
- Тесты действительно выполняются и проверяют поведение.
- Raw object можно сохранить, хэшировать и повторно прочитать.
- Секреты не попадают в logs/raw fixtures.

## Этап 2. Вертикальный срез Django

### Задачи

- Реализовать GHSA collector с pagination и resume.
- Реализовать deps.dev release collector.
- Реализовать OSV normalization и aliases.
- Реализовать affected ranges и fix observations.
- Реализовать Git collector и identity normalization.
- Рассчитать HHI и дополнительные maintenance metrics.
- Сформировать JSON profile с evidence.
- Проверить результаты вручную.

### Definition of Done

- Профиль Django воспроизводится из raw snapshot без сети.
- Каждый fixed release связан с advisory и registry timestamp.
- Отрицательные deltas классифицированы корректно.
- Каждая цифра HHI имеет window, commit set и metric version.
- Проблемные mappings явно помечены.

## Этап 3. Пилотная выборка

### Задачи

- Составить sampling frame по протоколу.
- Расширить сбор до 10–15 проектов.
- Реализовать bounded concurrency и rate-limit handling.
- Добавить exclusion ledger.
- Измерить coverage и missingness.
- Проверить все ambiguous mappings пилота.
- Уточнить полный sample size и трудоёмкость.

### Definition of Done

- Известны доли repository mappings, fixed versions и release timestamps.
- Известны основные причины exclusions.
- Повторный запуск не создаёт дубликаты.
- Можно оценить число events и применимость survival analysis.

## Этап 4. Dependency module и пользовательский профиль

### Задачи

- Добавить deps.dev resolved graph.
- Добавить parser выбранного PyPI lockfile format.
- Разделить declared/resolved/locked graphs.
- Интегрировать OSV-Scanner с pinned version.
- Реализовать vulnerable paths и graph metrics.
- Добавить HTML profile.
- Показывать coverage и provenance в интерфейсе.

Milestone `dependency_graph` ограничен resolved deps.dev graph, graph metrics, shortest vulnerable paths и CLI/JSON с offline reproduction. Lockfile parser, OSV-Scanner и интеграция graph в общий dataset остаются отдельной работой; graph Web/TUI относится к `research_ui`. Это ограничение не выдаёт resolved graph за lockfile приложения.

### Definition of Done

- Пользователь может отличить dependency advisory от root-project advisory.
- Путь до dependency воспроизводится из сохранённого graph.
- Cycles не нарушают обход.
- HTML не содержит отдельной версии исследовательских формул.

## Этап 5. Статистика и валидация

### Задачи

- Сформировать versioned analysis tables.
- Выполнить descriptive analysis.
- Реализовать patch-at-publication model.
- Реализовать Kaplan–Meier и Cox/AFT analysis.
- Учесть project clustering.
- Сформировать ручную validation sample.
- Рассчитать quality metrics.
- Выполнить robustness checks.

### Definition of Done

- Основные таблицы и модели повторяются одной командой.
- Нет случайного split по vulnerability rows для предиктивных утверждений.
- Validation report содержит errors и exclusions.
- Эффекты представлены с CI и без причинных преувеличений.

## Этап 6. Исследовательский релиз

### Задачи

- Добавить Streamlit поверх processed tables.
- Завершить data dictionary и dataset manifest.
- Настроить Docker reproduction.
- Сформировать frozen dataset archive.
- Проверить чистое воспроизведение.
- Добавить security checks собственного репозитория.
- Подготовить пример профиля и финальный research report.

### Definition of Done

- Независимый пользователь воспроизводит основные результаты из source + snapshot.
- Все processed files имеют hashes и schema versions.
- Dashboard работает без сети на frozen data.
- Известные ограничения указаны явно.

## Первые issues

1. Bootstrap Python package и CI.
2. Уточнить research protocol и pilot config.
3. Реализовать Pydantic schemas и SQLite model.
4. Реализовать immutable raw storage.
5. Реализовать GHSA collector с pagination/resume.
6. Реализовать deps.dev release timestamps.
7. Добавить OSV normalization и aliases.
8. Реализовать remediation observations.
9. Добавить Git collector и HHI.
10. Создать synthetic E2E fixture.
11. Сформировать JSON profile Django.
12. Провести ручную проверку вертикального среза.

Каждый issue должен иметь acceptance criteria и тест, который проверяет пользовательское/исследовательское поведение, а не только импорт модуля.

## Приоритеты при нехватке времени

### P0 — обязательно

- Research protocol.
- Raw provenance.
- GHSA/OSV/deps.dev/Git pipeline.
- Remediation observations.
- HHI и maintenance metrics.
- Synthetic tests.
- Validation sample.
- Reproducible analysis dataset и report.

### P1 — желательно

- HTML profile.
- Dependency graph.
- Robustness extensions.
- Docker reproduction.

### P2 — необязательно

- Streamlit dashboard.
- Scheduled monitoring.
- Дополнительные ecosystems.
- ML models.

P2 не должен реализовываться за счёт качества P0.

## Итоговый Definition of Done проекта

- [ ] Целевой CLI сценарий работает end-to-end.
- [ ] Cohort pipeline работает с resume и exclusions.
- [ ] Все метрики имеют definitions и provenance.
- [ ] Missing/not applicable/zero различаются.
- [ ] Unfixed observations обрабатываются как right-censored.
- [ ] Есть unit, contract, integration и E2E tests.
- [ ] CI зелёный на deliverable commit.
- [ ] Synthetic example повторяется без сети.
- [ ] Реальный вертикальный срез проверен вручную.
- [ ] Validation report содержит качество mappings и coverage.
- [ ] Dataset имеет manifest, hashes и data dictionary.
- [ ] Основной статистический отчёт воспроизводится одной командой.
- [ ] Не выполняется код исследуемых репозиториев.
- [ ] Секреты отсутствуют в Git, raw data и logs.
- [ ] Выводы сформулированы как ассоциации, если нет отдельного causal design.
