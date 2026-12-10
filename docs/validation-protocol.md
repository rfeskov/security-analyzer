# Протокол валидации данных и измерений

## Цель

Показать, что инструмент измеряет заявленные события, а ошибки сопоставления не определяют результаты исследования.

Валидация делится на:

1. техническую корректность кода;
2. полноту и согласованность данных;
3. ручную проверку mappings;
4. robustness исследовательских выводов.

## Автоматические data-quality checks

### Identity и package mapping

- Package purl соответствует ecosystem.
- Repository URL нормализован.
- Affected package и repository resolution разделены; GHSA `source_code_location` хранится как candidate/provenance.
- `RepositoryResolver` возвращает `match`, `unknown`, `registry_disagreement` или `ambiguous`; пустой `resolved_repository_url` при конфликте означает intentional fail-closed, а не отсутствие registry candidate.
- При `registry_disagreement` и `ambiguous_repository_mapping` Git collection пропускается, а build исключает maintenance windows и commits, включая legacy Git history; remediation observations сохраняются.
- Происхождение package–repository mapping не потеряно.
- Не подтверждённые registry metadata не отображаются как verified attestation.
- Ambiguous mappings не разрешаются молча по названию.

### Vulnerability normalization

- Alias groups не содержат явно конфликтующих canonical IDs без review.
- Withdrawn records помечены.
- Affected ranges имеют источник.
- Несколько fixed versions не перезаписывают друг друга.
- Fixed version соответствует правилам ecosystem.

### Timelines

- Все timestamps имеют timezone.
- Отрицательная signed delta классифицируется, а не отбрасывается.
- `event_observed=false` имеет censoring date.
- `censored=true` не имеет observed event duration.
- Registry release timestamp не заменяется commit timestamp без отдельного outcome name.

### Exposure windows

- Window заканчивается до publication, не включая будущую активность.
- Commit count соответствует сумме contributor shares.
- Пустые окна возвращают undefined metric.
- Bot и merge policy соответствуют config hash.

### Dependencies

- Тип графа указан.
- Nodes имеют versioned package IDs, где resolver предоставляет версии.
- Обход устойчив к циклам.
- Advisory на dependency не показывается как advisory на root package.
- Unresolved requirements не выдаются за locked versions.

## Ручная проверка вертикального среза

Для Django до расширения пилота:

- проверить связь package–repository;
- проверить каждую включённую advisory;
- проверить каждый fixed version и release timestamp;
- проверить классификацию pre/post publication;
- проверить HHI на небольшом выбранном окне независимым расчётом;
- убедиться, что profile содержит доказательства и coverage.

Вертикальный срез является инженерной проверкой, а не основанием для статистических выводов.

## Стратифицированная validation sample

После пилота формируется случайная подвыборка со стратификацией по:

- проектам;
- годам;
- источникам advisories;
- fixed/unfixed;
- pre/at/post-publication;
- single/multiple affected branches;
- severity;
- automatic mapping methods;
- уровню уверенности repository mapping.

В выборку включаются и «успешные», и проблемные/пограничные записи. Нельзя проверять только легко сопоставленные исправления.

Размер определяется после пилота на основе доли ошибок, доступного труда и требуемой точности оценки. Он фиксируется до просмотра итоговых statistical associations.

## Manual labels

Минимальные категории:

- `correct` — связь и timestamps подтверждены;
- `incorrect_vulnerability_mapping` — неверная уязвимость/пакет;
- `incorrect_fixed_version` — версия не является исправлением для range;
- `incorrect_release_timestamp` — неверная дата доступности;
- `incorrect_repository_mapping` — неверный source repository;
- `incomplete_mapping` — найдено не всё необходимое исправление;
- `uncertain` — доказательств недостаточно;
- `not_applicable` — запись не принадлежит целевой задаче.

Для каждого решения сохраняются reviewer, evidence URL, notes и timestamp. При наличии двух reviewers несогласия разрешаются по заранее описанной adjudication procedure.

## Реализованные pilot workbooks

Практический пошаговый процесс для независимого reviewer: [Independent Human Review Guide](human-review-guide.md).

```bash
make validation-prepare
make validation-prepare-offline # повторение из saved PyPI metadata без сети
make validation-score
```

Offline режим не отправляет HTTP requests, но требует, чтобы saved config, manifest и raw objects были materialized на локальном диске. macOS `compressed,dataless` cloud placeholders сначала необходимо materialize; иначе файловый `read()` может блокироваться, несмотря на отсутствие сетевых запросов в коде.

Файлы в `data/pilot/validation`:

- `repository-review.csv` — все 15 package/repository mappings с GHSA source и PyPI registry cross-check;
- `fix-mapping-review.csv` — 45 deterministic selected observations с project/classification/multi-branch coverage;
- `omission-review.csv` — expected/collected GHSA IDs для каждого проекта;
- `fix-omission-review.csv` — exhaustive upstream audit всех eligible observations для version-level fix-mapping recall;
- `cross-ecosystem-review.csv` — отдельная 16-row заготовка для проверки GHSA candidates в cross-ecosystem conflicts;
- `cross-ecosystem-review-sample.json` и `cross-ecosystem-quality.json` — scope, provenance и отдельный review quality этой заготовки;
- `review-metadata.json` — independent reviewers, adjudication procedure и disagreement records;
- `validation-sample.json` — seed, strata и scope;
- `quality-report.json` — precision, coverage, reviewer types, enumeration recall и upstream fix-mapping recall.

`cross-ecosystem-quality.json` оценивает отдельную заготовку conflict pairs и не включается в основной `ready_for_completion`. `confirmed_repository_url` не заменяет automatic resolution и сохраняется вместе с остальными review fields по `review_id`.

Для локального редактирования используется `obs review` / `make review-*`: Textual workbench показывает evidence и source fields, фильтрует pending rows, проверяет обязательные поля и сохраняет CSV атомарно. Он не выполняет сетевые запросы, не выбирает labels и не заменяет independence/adjudication metadata.

Поле `label` использует `correct`, `incorrect`, `uncertain`, `not_applicable`; конкретный `incorrect_*`/`incomplete_mapping` тип записывается в `error_type`. `reviewer_type` различает `human` и `agent`. Agent-assisted review является preliminary и не заменяет независимое человеческое подтверждение для финального research release.

При повторном `validation-prepare` существующие review fields сохраняются по `review_id`, поэтому обновление metadata не должно стирать работу reviewer. Для upstream audit также сохраняются `upstream_fixed_versions` и `upstream_search_scope`. Если изменился сам selection frame или наблюдения, требуется новая версия sample и проверка применимости старых labels.

`omission-review.csv` измеряет только GHSA advisory enumeration recall. Он не доказывает recall vulnerability-to-fix mappings.

### Exhaustive upstream fix-omission audit

`fix-omission-review.csv` содержит все eligible observations, а не только 45 строк precision sample. `candidate_upstream_urls` — отправные точки из repository URL и сохранённых GHSA/OSV references; они не являются автоматически проверенным evidence. Reviewer обязан проверить независимые upstream releases, tags, changelog, security advisories, issues или commits в пределах `observation_end`, не выполняя код исследуемого репозитория.

Для каждой строки reviewer заполняет:

- `upstream_fixed_versions` — полное множество fixed versions, подтверждённое независимым upstream audit; пустое множество допустимо только при документированном exhaustive search;
- `upstream_search_scope` — проверенные источники и границы поиска;
- `label`: `correct` только при точном совпадении collected/upstream sets, `incorrect` при расхождении версий или другой подтверждённой ошибке, `uncertain` при неполном аудите, `not_applicable` для записи вне целевой задачи. `incorrect_repository_mapping`, `incorrect_release_timestamp` и `incorrect_vulnerability_mapping` допускаются и при совпадающих version sets, поскольку это независимые от версий ошибки;
- `error_type`, независимые `evidence_url`, `notes`, reviewer и timestamp.

Для decided строк вычисляются version-level counts: TP — пересечение collected/upstream, FP — collected без upstream подтверждения, FN — upstream versions, пропущенные automated mapping. Recall равна `TP / (TP + FN)`, audit precision — `TP / (TP + FP)`. Scorer отклоняет labels, противоречащие этим множествам. Числовой recall публикуется только после resolved audit всех eligible observations; agent-only результат остаётся preliminary и не открывает completion gate.

`review-metadata.json` содержит `independent_reviewers` с `reviewer_id` и `independent_from_implementation: true`, `adjudication_procedure`, `adjudication_complete` и список `disagreements`. Каждая disagreement record требует `review_id`, `adjudicator_id`, `resolution`, `evidence_url` и `adjudicated_at`. Пустой список допустим, если отсутствие disagreements подтверждено завершённой adjudication.

`ready_for_completion` требует одновременно: resolved repository/fix samples, resolved exhaustive upstream audit, evidence-backed human labels, полный GHSA enumeration без missing IDs и complete review metadata. `not_applicable` является resolved label и исключается из precision denominator. Эти проверки не заменяют ответственность reviewers за достоверность evidence.

### Limited readiness (`ready_with_limitations`)

Не вся необходимая upstream информация существует или доступна. Поэтому `uncertain` может быть честным результатом human review, а не ошибкой, которую нужно искусственно устранить. Статус `ready_with_limitations` разрешён только когда:

- все planned repository/fix/upstream rows имеют любой human label: `correct`, `incorrect`, `uncertain` или `not_applicable`;
- reviewer ID, `reviewer_type=human`, evidence URL, notes и timestamp заполнены на каждой строке;
- `upstream_search_scope` документирует фактический поиск и cutoff на каждой upstream row;
- GHSA enumeration complete;
- `review-metadata.json` complete, включая independence и завершённую adjudication;
- labels не противоречат version sets или confirmed repository URLs.

`uncertain` не блокирует `ready_with_limitations`, но остаётся блокером строгого `ready_for_completion`. Пустые labels, agent-only reviews, missing evidence/search scope и incomplete metadata блокируют оба статуса.

Limited status означает только **exploratory analysis** с sensitivity analysis по quality/missingness. Он не разрешает confirmatory claims и не означает, что recall известен. Version-level recall остаётся `null`, пока exhaustive upstream audit не завершён. `not_applicable` по-прежнему требует документированной причины и не используется для удаления неудобных строк. Precision сообщается только among decided rows.

## Метрики качества

Для binary decision «корректное автоматическое сопоставление»:

\[
Precision=\frac{TP}{TP+FP}.
\]

Для оценки recall необходима размеченная совокупность, содержащая и найденные, и пропущенные истинные mappings:

\[
Recall=\frac{TP}{TP+FN}.
\]

Также сообщаются:

- coverage по каждому источнику;
- доля `uncertain`;
- error rate по mapping method;
- repository mapping error rate;
- timestamp disagreement;
- exclusions по причинам;
- inter-reviewer agreement, если reviewers несколько.

Одного accuracy недостаточно при несбалансированных labels.

## Независимая проверка метрик

На synthetic fixture и небольшом числе реальных project windows:

- HHI пересчитывается независимым скриптом или вручную;
- Top-K и contributors-to-50% проверяются по исходной таблице commits;
- remediation duration пересчитывается из исходных timestamps;
- censoring проверяется по observation cutoff;
- dependency paths сверяются с исходным graph.

## Robustness checks

Основные результаты повторяются с:

- 180- и 365-дневными exposure windows;
- включением и исключением merge commits;
- альтернативной bot policy;
- альтернативной identity map;
- GHSA и NVD publication dates;
- raw и normalized HHI;
- Top-1/contributors-to-50% вместо HHI;
- исключением низкокачественных repository mappings;
- только manually validated fix mappings.

Изменение знака или существенное изменение эффекта должно быть показано, а не скрыто выбором удобной спецификации.

## Validation report

Публикуемый отчёт содержит:

- sampling method;
- число проверенных записей;
- confusion counts, где применимо;
- precision/recall и uncertainty;
- типы ошибок с примерами;
- coverage и missingness;
- exclusions;
- изменения кода после обнаружения ошибок;
- повторную валидацию после существенных исправлений extractor;
- ограничения оставшейся непроверенной совокупности.

Если после обнаружения ошибок меняется normalization или metric definition, processed dataset и analysis version увеличиваются, а старые результаты не смешиваются с новыми.
