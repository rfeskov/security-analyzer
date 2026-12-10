# Черновой исследовательский протокол

**Статус:** draft. Перед полноценным сбором данных протокол необходимо уточнить по результатам пилота и зафиксировать до запуска основного анализа.

## Рабочая тема

Связь структуры сопровождения открытых программных проектов с доступностью исправленных релизов после публикации сведений об уязвимостях.

## Основной вопрос

Связаны ли организационные характеристики сопровождения OSS-проектов с тем, насколько быстро пользователям становится доступен исправленный релиз?

Термин «время реакции maintainer» не используется без оговорок: приватная дата первоначального сообщения обычно недоступна.

## Исследовательские вопросы

- **RQ1:** Насколько полно и точно автоматический конвейер сопоставляет advisories, affected ranges, fixed versions и registry releases?
- **RQ2:** Связана ли концентрация активности contributors с наличием исправления на момент публикации и последующей задержкой?
- **RQ3:** Сохраняется ли связь после учёта активности, размера, возраста проекта, severity и года публикации?
- **RQ4:** Насколько выводы зависят от окна HHI, identity resolution, обработки ботов и источника даты публикации?

## Гипотезы

### Основная гипотеза H1

Более высокая концентрация commit activity связана с меньшей вероятностью наличия исправленного релиза на момент публикации и большей задержкой последующего исправления.

- Независимая переменная: HHI за 365 дней до выбранной даты публикации.
- Результаты: patch-at-publication и post-publication delay.
- Направление и функциональная форма проверяются, а не предполагаются доказанными.

### Вторичная гипотеза H2

Наличие определённых security development practices связано с более высокой доступностью исправлений.

H2 исследуется только при наличии исторически корректных measurements. Текущий Scorecard snapshot не переносится автоматически на прошлые события.

### Дополнительное направление H3

Dependency centrality может помогать прогнозировать будущий downstream impact. Для проверки используется временной дизайн `graph at t → events after t`, а не две метрики, математически вычисленные из одного и того же итогового графа.

H3 не является обязательной частью основного MVP.

## Целевая популяция

Для remediation analysis:

- пакеты PyPI;
- публичный GitHub repository;
- проверяемая связь package–repository;
- хотя бы одна reviewed advisory в observation window;
- достаточные данные для построения хотя бы одного exposure window.

Выводы распространяются на **проекты с зарегистрированными advisories, удовлетворяющие критериям**, а не на весь OSS.

Для исследования вероятности появления уязвимости потребуется отдельная denominator sample, включающая проекты без advisories. Смешивать две задачи нельзя.

## Период наблюдения

Черновые значения:

- начало: `2022-01-01T00:00:00Z`;
- конец: `2026-01-01T00:00:00Z`, exclusive.

Период соответствует 2022–2025 годам. Реальный пример Django 2026 года используется только для инженерной проверки и не включается автоматически в эту выборку.

## Выборка

1. Составить sampling frame до просмотра результатов гипотез.
2. Зафиксировать inclusion/exclusion criteria.
3. Провести вертикальный срез на Django.
4. Выполнить пилот на 10–15 проектах.
5. Оценить покрытие, число событий и вариативность exposures.
6. Определить полный размер выборки по данным пилота и power/precision considerations.

### Реализованный deterministic pilot

Скрипт `scripts/build_pilot_sample.py` формирует sampling frame до сбора remediation outcomes:

- GHSA reviewed, ecosystem `pip`, publication 2022–2025, malware и withdrawn records не включаются;
- package canonicalization через PyPI/PEP 503;
- source repository обязан быть явным `https://github.com/{owner}/{repo}` из `source_code_location`;
- единица sampling frame — уникальная пара canonical package + repository;
- ранжирование: SHA-256 от `seed + package_purl + repository_url`, ascending, seed `42`;
- первые 15 entries образуют пилот; popularity, размер и результат исправления в ranking не используются;
- raw GHSA pages и их SHA-256 сохраняются в `data/raw/pilot-sampling`;
- полный ranked frame и selection metadata сохраняются в `data/processed/pilot-sampling-frame.json`;
- выбранный список фиксируется в `configs/pypi-pilot-projects.csv`.

Affected package и source repository определяются отдельно. GHSA `source_code_location` является только candidate/provenance, особенно для multi-package advisories. `RepositoryResolver` сравнивает его с PyPI metadata: `match` и `unknown` оставляют кандидата как `needs_validation`; при `registry_disagreement` и `ambiguous_repository_mapping` resolved repository отсутствует, Git collection и maintenance windows исключаются, а remediation observations сохраняются. Registry candidate сам по себе не является human verification. `scripts/check_cross_ecosystem_advisories.py` применяет тот же resolver к каждому PyPI-пакету во всех cross-ecosystem advisories из saved sampling frame; withdrawn records сохраняются в report, но исключаются из assessment counts. Для conflict pairs `scripts/prepare_cross_ecosystem_review.py` формирует отдельный human review workbook с `confirmed_repository_url` и сохранением labels при regeneration.

Пилот не является случайной выборкой всех PyPI projects: генерализация ограничена определённой выше популяцией package/repository pairs с reviewed GHSA advisories.

Тридцать–пятьдесят проектов рассматриваются как exploratory sample, а не основание для сложного ML.

## Inclusion criteria

- canonical PyPI package;
- однозначный или вручную подтверждённый source repository;
- доступная Git history;
- advisory попадает в observation window;
- достаточная активность для заранее определённого exposure calculation.

Минимальный commit threshold не выбирается произвольно: сначала измеряется распределение в пилоте, затем правило фиксируется и проверяется sensitivity analysis.

## Exclusion reasons

Каждое исключение сохраняется с машинным кодом и пояснением:

- `repository_not_found`;
- `ambiguous_repository_mapping`;
- `unsupported_version_scheme`;
- `advisory_withdrawn`;
- `duplicate_alias`;
- `insufficient_exposure_window`;
- `missing_release_timestamp`;
- `invalid_timeline`;
- `manual_validation_failed`.

Withdrawn records не используются как обычные подтверждённые уязвимости, но сохраняются для audit.

## Exposures

Основной exposure:

\[
HHI_{p,t}=\sum_i s_{i,p,[t-365,t)}^2.
\]

Дополнительные:

- Top-1 и Top-5 share;
- active contributors;
- contributors-to-50%;
- commit count;
- project age и activity controls.

Commit share — proxy для структуры активности, а не release authority или security responsibility.

## Outcomes и временная модель

### Описательная величина

\[
T_{release}=t_{fixed\ release}-t_{publication}.
\]

Знак сохраняется. Отрицательное значение означает, что релиз предшествовал выбранной дате публикации, а не «отрицательную скорость исправления».

### Основной результат

`patch_available_at_publication`: доступен ли хотя бы один исправленный релиз к выбранному моменту публикации.

### Вторичный результат

Для записей без исправления на момент публикации — время от публикации до первого исправленного релиза.

Если исправление отсутствует к `observation_end`, наблюдение является правоцензурированным:

```text
event_observed = false
censored = true
censoring_date = observation_end
```

Нельзя заменять такие наблюдения нулём или автоматически удалять.

### Источники дат

Primary source задаётся конфигурацией. GHSA publication timestamp называется именно `ghsa_published_at`, а не универсальным `first_disclosure_at`.

NVD и другие проверяемые даты сохраняются отдельно и используются в sensitivity analysis. Поиск фактического первого публичного сообщения — отдельная, более трудоёмкая задача с ручной валидацией.

### Несколько affected branches

Сначала сохраняются все fixed versions и registry timestamps. Для project-level primary outcome используется earliest verified fixed release. Branch-level observations остаются доступными для secondary analysis и не считаются независимыми уязвимостями.

## Security practices

- Использовать отдельные проверки, а не только aggregate Scorecard score.
- Фиксировать версию scanner и происхождение результата.
- Не применять текущие значения к прошлым уязвимостям без исторического обоснования.
- `unknown` и `not applicable` не превращать в нулевую практику.

## Статистический план

1. Описать sample selection и exclusions.
2. Привести coverage и missingness по источникам.
3. Использовать median/IQR и распределения, не только средние.
4. Для patch-at-publication рассмотреть logistic model с размером эффекта и CI.
5. Для delayed fixes использовать Kaplan–Meier и Cox или AFT model.
6. Учитывать кластеризацию уязвимостей внутри проекта; при малых числах clusters делать осторожные exploratory выводы.
7. Включить заранее выбранные controls: project activity, age, size, severity, year; версии CVSS не смешивать без правила.
8. Провести robustness checks для 180/365-дневных окон, bots, merge commits, identity mapping и disclosure dates.
9. Сообщать effect sizes и confidence intervals, а не только p-values.
10. Для множества вторичных гипотез заранее определить подход к multiplicity.

## Предиктивное расширение

ML не требуется. Если позднее возникнет предиктивная задача:

- baseline обязателен;
- splitting выполняется по project, а не случайно по vulnerability rows;
- временная валидация используется для будущих событий;
- один проект не попадает одновременно в train и test;
- сообщаются calibration и ограничения генерализуемости.

## Валидация

RQ1 требует отдельной ручной проверки. См. [validation protocol](validation-protocol.md). Без оценки качества mappings статистические связи могут отражать ошибки инструмента.

Допускаются два исхода validation: строгий `ready_for_completion` с resolved mappings и известной recall и `ready_with_limitations` с полным human review, но документированными `uncertain`/missingness. Limited readiness не является завершением strict validation и допускает только exploratory analysis с sensitivity analysis; confirmatory claims запрещены. `uncertain` не заменяется на `not_applicable` ради прохождения gate.

## Воспроизводимость

Сохраняются:

- research config и его SHA-256;
- source code commit;
- raw snapshot manifests;
- database schema version;
- analysis version;
- dependency lockfile;
- random seed;
- excluded observations;
- final dataset manifest.

Основной анализ должен повторяться одной командой на сохранённых raw/processed snapshots без обращения к API.

## Интерпретация

Наблюдательный дизайн выявляет ассоциации. Более быстрые проекты могут одновременно иметь больше ресурсов, contributors и лучшие security practices. Результаты не должны формулироваться как доказанный причинный эффект концентрации.
