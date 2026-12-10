# Модель данных и словарь сущностей

## Хранилища

- **Raw objects:** неизменяемые исходные ответы и collection manifests.
- **SQLite:** нормализованные сущности и связи.
- **Parquet:** versioned analytical tables для статистики.
- **Validation files:** ручные решения и качество mappings.

## Общие соглашения

- IDs являются стабильными внутри dataset version.
- Все timestamps — UTC с явным `Z`/offset.
- Package identity использует Package URL там, где это возможно.
- Каждая производная запись содержит `extractor_version`.
- Отсутствие значения не кодируется пустой строкой или нулём.
- Удалённые/withdrawn исходные записи сохраняются для audit, но получают соответствующий статус.

## Project

| Поле | Тип | Описание |
|---|---|---|
| `project_id` | string | Внутренний стабильный ID |
| `repository_url` | string | Repository URL проекта; до validation может быть GHSA candidate |
| `package_purl` | string/null | Package URL |
| `ecosystem` | string | Например, `PyPI` |
| `repository_mapping_method` | string | Attestation, registry metadata, manual и т. п. |
| `repository_mapping_provenance` | string | Исходный provenance, например `UNVERIFIED_METADATA` |
| `repository_mapping_confidence` | string/number | Заранее определённая шкала |
| `validation_status` | string | `unvalidated`, `validated`, `rejected` |
| `created_at` | timestamp | Время создания нормализованной записи |

## RepositoryResolution report

| Поле | Тип | Описание |
|---|---|---|
| `package_purl` | string | Affected package из advisory, независимо от repository resolution |
| `ghsa_candidate_repository_url` | string/null | Нормализованный GHSA `source_code_location` candidate |
| `registry_repository_urls` | list[string] | GitHub candidates из registry metadata |
| `resolved_repository_url` | string/null | Repository, разрешённый для Git collection; `null` при conflict/ambiguous |
| `automatic_assessment` | string | `match`, `unknown`, `registry_disagreement`, `ambiguous` |
| `mapping_status` | string | Статус в sample dataset, не human verification |
| `mapping_method` | string | Комбинация GHSA/registry evidence |
| `git_collection_allowed` | boolean | Разрешён ли Git collection по automatic resolution |
| `notes` | string | Причина и ограничения решения |

Cross-ecosystem batch дополнительно сохраняет `advisory_id`, `cve_id`, `affected_packages`, `affected_ranges` и `research_eligible`. Withdrawn advisory сохраняется с `research_eligible=false` и не входит в `assessment_counts`; `match` и `unknown` остаются автоматическими `needs_validation`, а не human labels.

В `cross-ecosystem-review.csv` поле `confirmed_repository_url` содержит независимо выбранный reviewer репозиторий. `correct` означает, что GHSA candidate подходит пакету и совпадает с confirmed URL; `incorrect` означает, что GHSA candidate не подходит. Пустой confirmed URL при `incorrect` допускает documented exclusion, а automatic `resolved_repository_url` при conflict остаётся пустым.

## Validation readiness

`quality-report.json` использует `schema_version=3`; `cross-ecosystem-quality.json` — `schema_version=2`.

- `ready_for_completion` — strict status: все decided rows, complete exhaustive upstream audit и complete metadata.
- `ready_with_limitations` — все planned rows имеют human labels, включая `uncertain`, evidence/search scope и complete metadata; допускается только exploratory analysis.
- `limitations.uncertain_rows` — IDs неопределённых записей по workbook.
- `limitations.not_applicable_rows` — IDs записей с documented exclusion.
- `limitations.precision_scope` — напоминание, что precision вычисляется among decided rows only.
- `limitations.recall_estimated` — `true` только при полном upstream audit; иначе `false`, а recall остаётся `null`.
- `limitations.analysis_mode` — `standard` при strict completion, `exploratory_only` при limited readiness и `not_ready` при незавершённой validation.

## ProjectWindow

| Поле | Тип | Описание |
|---|---|---|
| `project_window_id` | string | ID окна |
| `project_id` | FK | Проект |
| `window_start` | timestamp | Inclusive |
| `window_end` | timestamp | Exclusive |
| `window_definition` | string | Например, `rolling_365d_before_ghsa` |
| `commit_count` | integer/null | Included commits |
| `active_contributors` | integer/null | После identity normalization |
| `hhi` | number/null | Основная concentration metric |
| `top_1_share` | number/null | Доля largest contributor |
| `top_5_share` | number/null | Доля пяти largest contributors |
| `contributors_to_50pct` | integer/null | Minimum contributors covering 50% |
| `merge_commit_policy` | string | `include`/`exclude` и версия правила |
| `bot_policy_version` | string | Версия bot filtering |
| `identity_map_version` | string | Версия identity map |
| `metric_version` | string | Версия extractor |

## ContributorIdentity

| Поле | Тип | Описание |
|---|---|---|
| `identity_id` | string | Нормализованный ID |
| `project_id` | FK | Область identity map |
| `aliases` | JSON | Исходные names/emails/logins без лишней публикации персональных данных |
| `identity_method` | string | Automatic/manual rule |
| `is_bot` | boolean/null | Статус bot filtering |
| `validation_status` | string | Статус проверки |

## Vulnerability

| Поле | Тип | Описание |
|---|---|---|
| `vulnerability_id` | string | Внутренний canonical ID |
| `canonical_source_id` | string | Выбранный внешний ID |
| `aliases` | JSON | GHSA/CVE/OSV/PYSEC и другие IDs |
| `ghsa_published_at` | timestamp/null | Именно дата GHSA |
| `nvd_published_at` | timestamp/null | Именно дата NVD |
| `other_publication_dates` | JSON | Дополнительные timestamp + source |
| `severity` | JSON | Значения с типом CVSS и источником |
| `withdrawn_at` | timestamp/null | Withdrawal status |
| `raw_object_refs` | JSON | Ссылки на raw evidence |

## AffectedRange

| Поле | Тип | Описание |
|---|---|---|
| `affected_range_id` | string | ID range |
| `vulnerability_id` | FK | Уязвимость |
| `package_purl` | string | Затронутый пакет |
| `range_type` | string | `ECOSYSTEM`, `GIT` и т. п. |
| `introduced` | string/null | Исходное событие |
| `fixed_version` | string/null | Fixed version, если известна |
| `vulnerable_version_range` | string/null | Исходное текстовое представление |
| `source_url` | string | Источник диапазона |
| `validation_status` | string | Статус сопоставления |

## Release

| Поле | Тип | Описание |
|---|---|---|
| `release_id` | string | ID versioned package |
| `package_purl` | string | Без версии |
| `version` | string | Canonical/original version |
| `registry_published_at` | timestamp/null | Время доступности в registry |
| `source_repository_url` | string/null | Заявленный source |
| `repository_relation_provenance` | string/null | Происхождение связи |
| `source_url` | string | Источник release metadata |

## FixObservation

| Поле | Тип | Описание |
|---|---|---|
| `fix_observation_id` | string | ID observation |
| `vulnerability_id` | FK | Уязвимость |
| `project_id` | FK | Проект |
| `publication_at` | timestamp/null | Выбранная primary дата |
| `publication_source` | string | Например, `ghsa_published_at` |
| `fixed_release_id` | FK/null | Выбранный earliest release |
| `fixed_release_at` | timestamp/null | Registry timestamp |
| `signed_release_delta_seconds` | number/null | Описательная signed delta |
| `classification` | string | Класс из metric definitions |
| `patch_available_at_publication` | boolean/null | Primary outcome |
| `event_observed` | boolean/null | Survival event flag |
| `censored` | boolean/null | Right censoring flag |
| `censoring_date` | timestamp/null | Observation cutoff |
| `mapping_method` | string | Способ vulnerability–fix association |
| `mapping_validated` | boolean/null | Ручной validation status |

## Evidence

| Поле | Тип | Описание |
|---|---|---|
| `evidence_id` | string | ID доказательства |
| `entity_type` | string | Тип связанной записи |
| `entity_id` | string | ID связанной записи |
| `source_url` | string | Проверяемый источник |
| `raw_object_sha256` | string | Hash raw object |
| `extractor_version` | string | Версия логики |
| `mapping_method` | string/null | Способ связи |
| `validation_status` | string | Результат проверки |

## DependencySnapshot

| Поле | Тип | Описание |
|---|---|---|
| `dependency_snapshot_id` | string | ID graph snapshot |
| `root_version_purl` | string | Root package version |
| `graph_type` | string | `declared`, `resolved`, `locked` |
| `resolved_at` | timestamp/null | Время/историческая привязка |
| `resolution_method` | string | deps.dev/native lockfile и версия |
| `resolver_version` | string/null | Версия resolver |
| `source_raw_sha256` | string | Raw evidence |

## DependencyEdge

| Поле | Тип | Описание |
|---|---|---|
| `dependency_snapshot_id` | FK | Graph snapshot |
| `from_version_purl` | string | Исходный node |
| `to_version_purl` | string | Dependency node |
| `relation_type` | string | Runtime/dev/optional и т. п. |
| `depth` | integer/null | По заданному path definition |
| `requirement` | string/null | Исходное ограничение |

## RawObject

| Поле | Тип | Описание |
|---|---|---|
| `raw_object_sha256` | string | Content hash |
| `source_name` | string | GHSA/OSV/deps.dev/GitHub/Scorecard |
| `source_url` | string | Sanitized source URL |
| `retrieved_at` | timestamp | Collection timestamp |
| `http_status` | integer/null | Результат запроса |
| `etag` | string/null | Conditional-request metadata |
| `api_version` | string/null | Версия API/scanner |
| `collection_run_id` | string | Запуск коллектора |
| `storage_path` | string | Относительный путь |

## Exclusion

| Поле | Тип | Описание |
|---|---|---|
| `entity_type` | string | Project/vulnerability/release |
| `entity_id` | string | Исключённая запись |
| `reason_code` | string | Машинный код |
| `reason_detail` | string | Пояснение |
| `excluded_at_stage` | string | Этап конвейера |
| `source_evidence_id` | string/null | Evidence |

## ValidationRecord

| Поле | Тип | Описание |
|---|---|---|
| `validation_id` | string | ID решения |
| `entity_type` | string | Тип проверяемой записи |
| `entity_id` | string | Проверяемая запись |
| `reviewer_id` | string | Псевдоним reviewer |
| `label` | string | `correct`, `incorrect`, `uncertain` и т. п. |
| `error_type` | string/null | Тип найденной ошибки |
| `evidence_url` | string | Ручное доказательство |
| `notes` | string | Комментарий |
| `validated_at` | timestamp | Время проверки |
| `adjudication_status` | string | Согласование при нескольких reviewers |

## DatasetManifest

Минимальный JSON:

```json
{
  "dataset_version": "0.1.0",
  "research_config_sha256": "...",
  "source_code_commit": "...",
  "raw_snapshot_manifest_sha256": "...",
  "database_schema_version": 1,
  "analysis_version": "0.1.0",
  "random_seed": 42
}
```

Manifest также должен содержать список processed files, их hashes, число строк и ссылки на metric/data dictionary versions.
