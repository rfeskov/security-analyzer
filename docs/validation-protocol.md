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

```bash
make validation-prepare
make validation-score
```

Файлы в `data/pilot/validation`:

- `repository-review.csv` — все 15 package/repository mappings с GHSA source и PyPI registry cross-check;
- `fix-mapping-review.csv` — 45 deterministic selected observations с project/classification/multi-branch coverage;
- `omission-review.csv` — expected/collected GHSA IDs для каждого проекта;
- `validation-sample.json` — seed, strata и scope;
- `quality-report.json` — precision, coverage, reviewer types и enumeration recall.

Поле `label` использует `correct`, `incorrect`, `uncertain`, `not_applicable`; конкретный `incorrect_*`/`incomplete_mapping` тип записывается в `error_type`. `reviewer_type` различает `human` и `agent`. Agent-assisted review является preliminary и не заменяет независимое человеческое подтверждение для финального research release.

При повторном `validation-prepare` существующие review fields сохраняются по `review_id`, поэтому обновление metadata не должно стирать работу reviewer. Если изменился сам selection frame или наблюдения, требуется новая версия sample и проверка применимости старых labels.

`omission-review.csv` измеряет только GHSA advisory enumeration recall. Он не доказывает recall vulnerability-to-fix mappings: для последнего нужен отдельный exhaustive omission audit независимых upstream источников.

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
