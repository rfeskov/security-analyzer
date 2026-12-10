# AGENTS.md

## Назначение проекта

OpenSource Security Observatory — исследовательский конвейер для воспроизводимого анализа OSS maintenance и доступности исправлений известных уязвимостей. Это не сканер неизвестных уязвимостей и не единый security score.

Основная документация:

- `README.md` — запуск и текущий интерфейс;
- `docs/current-status.md` — фактическое состояние и ограничения;
- `docs/implementation-plan.md` — общий план core;
- `docs/interface-plan.md` — Web/TUI требования и milestones;
- `docs/production-readiness.md` — production gates и verification records;
- `docs/release-process.md` — artifacts, SBOM, audits и container release;
- `roadmap.yaml` — машинный источник статусов основного research/production трека;
- `roadmap-saas.yaml` — независимый учебный SaaS-трек Practical Works 5–6;
- `roadmap-saas78.yaml` — backup/recovery трек Practical Works 7–8;
- `docs/saas-backup-recovery-plan.md` — backup/restore procedure, RTO/RPO и evidence;
- `docs/saas-plan.md` — scope, API, tenancy и Definition of Done учебного SaaS;
- `docs/saas-design.md` и `docs/saas-acceptance-results.md` — Practical Work 5 brief и фактический Practical Work 6 evidence;
- `docs/research-protocol.md` — исследовательские определения и выборка;
- `docs/human-review-guide.md` — пошаговый independent human review и completion gate;
- `docs/testing-harness.md` — тестирование и воспроизведение;
- `docs/dependency-graph.md` — graph semantics, команды и ограничения.

## Текущий следующий milestone

`dependency_graph` завершён: deps.dev resolved graph, provenance, graph metrics, shortest vulnerable paths и offline replay проверены. Следующий незавершённый milestone — `manual_validation`, он `in_progress`; до независимой проверки mappings, fork adjudication и upstream fix omission audit confirmatory analysis запрещён. `ready_with_limitations` допускается только при human labels на всех planned rows, evidence/search scope и complete independence/adjudication; он разрешает exploratory analysis с sensitivity analysis, но не strict completion и не confirmatory claims. `release_engineering` приостановлен с 7/8 records: нужны genuine remote CI run и rebuild/smoke/scans для graph/SaaS-enabled source. При смене milestone обновить это поле, `roadmap.yaml` и `docs/current-status.md` одновременно.

Не начинать `public_jobs` без отдельной реализации описанных в `docs/interface-plan.md` ограничений безопасности.

## Команды

```bash
make setup       # установить locked dependencies и пересобрать локальный пакет
make lint        # Ruff, format check и mypy
make test        # все offline tests с coverage
make e2e         # E2E tests
make reproduce   # Django build/validate/report без сети
make progress    # основной research/production roadmap
uv run --no-sync python scripts/check_progress.py roadmap-saas.yaml # учебный SaaS roadmap
make test-web    # HTML contracts и Playwright browser tests
make test-tui    # Textual Pilot и offline TUI tests
make test-remote # Local/HTTP parity и remote TUI tests
make test-graph  # Synthetic graph metrics, cycles и offline CLI replay
make test-saas   # Tenancy, workflow, limits и concurrency tests
make saas-init   # Миграции и synthetic tenants A/B для SaaS
make saas        # Локальный multi-tenant SaaS на 127.0.0.1:8000
make saas-acceptance # HTTP checks против запущенного Docker SaaS
make saas78-demo   # Реальный Docker backup/failure/restore experiment для PW7–8
make saas78-panels # HTML и Playwright screenshots из сохранённого PW7–8 evidence
make progress-saas78 # Backup/recovery roadmap
make progress-saas # Учебный SaaS roadmap
make graph       # Live deps.dev graph для Django 5.2.16
make reproduce-graph # Offline rebuild из latest graph snapshot
make tui         # локальный TUI для Django snapshot
make tui-remote  # TUI через API на 127.0.0.1:8000
make web         # локальная Web-витрина и API на 127.0.0.1:8000
make release     # wheel/sdist, SBOM, dependency audit и release manifest
make container-release # non-root container build/smoke, требует Docker daemon
make scan-container # Trivy high/critical scan, требует image и Trivy
make pilot-sample # deterministic 15-project frame + PyPI repository resolution, требует GHSA API
make pilot-collect # изолированный pilot snapshot в data/pilot
make pilot-build  # build/validate/report для pilot snapshot
make check-cross-ecosystem # Cross-ecosystem package resolution + live PyPI metadata
make check-cross-ecosystem-offline # Cross-ecosystem replay из saved registry snapshots
make cross-review-prepare # 16-row cross-ecosystem human review workbook
make cross-review-score # Cross-ecosystem review quality report
make review-repository # Interactive repository mapping review
make review-fix # Interactive fix-mapping review
make review-omissions # Interactive upstream omission review
make review-cross # Interactive cross-ecosystem review
make validation-prepare # repository/fix/GHSA/upstream review workbooks
make validation-prepare-offline # workbooks из hash-checked saved PyPI metadata без сети
make validation-review  # consistency review только для unlabeled rows
make validation-score # precision, coverage, enumeration и upstream fix-mapping recall
make test-network # только явно запрошенные live API smoke tests
```

Дополнительный read-only API для interface/Web:

```bash
uv run --no-sync obs web --config configs/django-vertical-slice.yaml \
  --host 127.0.0.1 --port 8000
```

Команды после setup используют `uv run --no-sync`. Не менять окружение неявно перед воспроизведением.

## Обязательные проверки

Перед завершением изменения:

1. Запустить релевантные тесты во время работы.
2. Запустить `make lint` и `make test` на итоговом diff.
3. Для изменений snapshot/core выполнить `make reproduce`.
4. Для изменений roadmap/harness выполнить `make progress`.
5. Проверить пользовательский сценарий end-to-end, а не только imports.
6. Обновить `docs/current-status.md` и evidence при изменении поведения.
7. Не выдавать Dockerfile за проверенный образ, CI workflow — за удалённо зелёный CI, а fixture — за реальную исследовательскую выборку без соответствующей проверки.

Если проверку выполнить невозможно, явно записать блокер в `docs/current-status.md` и в итоговом сообщении.

## Отслеживание прогресса

`roadmap.yaml` — источник статусов основного research/production трека. `roadmap-saas.yaml` — независимый источник статусов локального учебного SaaS PW5–6; `roadmap-saas78.yaml` — отдельный backup/recovery трек PW7–8. Их статусы не суммируются: завершение учебных треков не закрывает research, production или `public_jobs` milestones.

Допустимые статусы:

- `pending`;
- `in_progress`;
- `done`.

Правила:

- В пределах каждого roadmap одновременно не более одного `in_progress`.
- Начинать milestone можно только после `done` всех `depends_on`.
- При начале установить `in_progress`, при использовании TodoList зеркалировать milestone там.
- `next_milestone` должен указывать на следующий незавершённый milestone; если все milestones завершены, используется `null`.
- Не отмечать `done` за каркас, пустые handlers, imports или документацию без работающего поведения.
- Для `done` обязательны непустой `evidence` и выполненный Definition of Done из соответствующего плана.
- `evidence` содержит исходные файлы/тесты/документы, существующие в чистом checkout.
- `runtime_evidence` содержит generated artifacts; их отсутствие в чистом checkout не блокирует CI, но локально отображается трекером.
- Перед `done` обновить evidence и следующий milestone; для основного трека также `docs/current-status.md`, для SaaS — текущее состояние в соответствующем плане и `docs/current-status.md`.
- `make progress`, `make progress-saas` и `make progress-saas78` должны проходить локально; основной roadmap также проверяется в CI.

Production gates дополнительно подчиняются `docs/production-readiness.md`:

- `production_gate: true` требует непустой `verification.required` и `verified_at`.
- Для `done` каждый required record обязан ссылаться на реально выполненную успешную проверку.
- Пустые, фиктивные, `todo`, устаревшие или нерелевантные records запрещены.
- `make progress` проверяет наличие records, но не доказывает истинность внешних проверок; ответственный за статус обязан проверить их содержимое.
- Verification records не должны содержать secrets или credentials.
- Container release сохраняет полный high/critical scan; fixable findings блокируют release, а unfixed findings требуют отдельного review и не скрываются через `--ignore-unfixed`.
- `public_read_only` нельзя завершить до release engineering, snapshot lifecycle, security/privacy, operations и reliability gates.
- `public_jobs` остаётся отдельным optional product и требует собственных production verification records.

Изменение требований выполняется в плане, изменение фактического статуса — в соответствующем roadmap. Не смешивать эти операции без необходимости.

## Архитектурные инварианты

- `collect` получает данные и пишет immutable raw snapshots.
- Affected package и repository resolution разделены; GHSA `source_code_location` — только candidate/provenance. При `registry_disagreement`/`ambiguous_repository_mapping` Git collection и legacy Git-derived maintenance tables исключаются, remediation observations сохраняются.
- `build`, `validate` и `report` работают из сохранённого snapshot без сети.
- `graph --run-id` повторяет dependency analysis из raw snapshot без сети и проверяет SHA-256.
- Повторный build на одном snapshot и config даёт одинаковые processed tables.
- Raw responses не перезаписываются; resume несовместим с другим config/sample fingerprint.
- Нормализованная база заменяется атомарно только после успешного build.
- Производные записи имеют stable IDs, source URL, raw SHA-256 и extractor version.
- Web/TUI используют общий `ReportQueryService` и presentation DTO, а не отдельные копии формул.
- Web/TUI/API не обращаются к ORM напрямую и не меняют исследовательские данные при чтении.
- Local review workbench не выполняет сетевые запросы и не выбирает labels за reviewer; CSV обновляется атомарно, а independence/adjudication заполняются отдельно.
- Snapshot-dependent ресурсы адресуются через `run_id`; `latest` — alias.
- `analyze`, dependency graph и statistical UI не объявляются реализованными до появления соответствующего core и E2E.
- SaaS использует отдельные app/database и только synthetic data; исследовательская read-only витрина не получает tenant write endpoints.
- Tenant определяется только из verified token; все customer-data lookups и writes обязаны быть tenant-scoped.
- SaaS allowance проверяется атомарно с созданием analysis; `test-token-a/b` — только публично документируемые synthetic credentials, не production secrets.
- PW7–8 использует только dedicated Compose project `cc-pw78`; нельзя удалять PW5–6 volume ради эксперимента.
- SaaS backup выполняется через SQLite online backup и хранится вне working volume; restore требует остановленного app, integrity checks и явного `--replace`.

## Исследовательские инварианты

- GHSA publication не называется автоматически первым публичным раскрытием.
- Fixed release определяется через registry timestamp, а не только commit/tag timestamp.
- Pre-publication fixes не получают отрицательную post-publication duration.
- Unfixed observations обрабатываются как right-censored, а не как нулевые или автоматически исключённые.
- `unknown`, `not applicable`, `not collected`, `not found` и `0` различаются.
- Все fixed branches сохраняются; primary aggregation выбирает earliest verified release по протоколу.
- HHI вычисляется за окно до publication с явной identity/bot/merge policy.
- Commit share не равен release authority.
- Наблюдательные связи не формулируются как доказанная причинность.
- Missing advisory не означает отсутствие уязвимости.
- deps.dev resolved graph не равен lockfile приложения; graph path не доказывает exploitability.
- Root-package и dependency advisory keys не смешиваются; aliases не считаются независимыми CVE.
- Один Django-пример не является исследовательской выборкой.

## Безопасность

- Не запускать install/build/scripts/submodules анализируемых репозиториев.
- subprocess вызывается списком аргументов без shell interpolation.
- GitHub token отправляется только на `api.github.com`, никогда на OSV/deps.dev.
- Не записывать секреты в Git, raw data, logs, fixtures, reports или URLs.
- Не читать и не копировать локальные secret files ради диагностики.
- Публичные views не содержат raw contributor emails.
- Публичный read-only хостинг не предоставляет write/jobs endpoints.
- Произвольные repository URLs для публичных jobs допускаются только после URL/SSRF validation, quotas и worker isolation из interface plan.

## Тестирование

- Новые расчёты получают известные expected values до/вместе с реализацией.
- Contract tests используют sanitized saved API responses.
- Integration tests проверяют migrations, resume и storage semantics.
- E2E использует mock HTTP и настоящий временный Git repository.
- Network tests имеют маркер `network` и не нужны для offline reproduction.
- Тесты не должны обращаться к live APIs по умолчанию.
- Для interface: API contracts, Playwright и Textual Pilot согласно `docs/interface-plan.md`.
- Не сравнивать только HTML snapshots: проверять значения, evidence и поведение.

## Изменения документации

При изменении архитектуры, команд, roadmap semantics, research definitions или процесса проверки обновить связанные документы и этот `AGENTS.md`, если затронуты его правила.

Не переписывать исторические результаты задним числом. Новые metric/extractor definitions требуют новой версии и повторного build.
