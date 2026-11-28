# Пример: Django GHSA-wvqv-fj8w-qmhm

## Назначение

Это реальный инженерный пример сопоставления advisory, fixed version и registry release timestamp. Он не является итоговым исследовательским наблюдением и не включается автоматически в выборку 2022–2025 годов.

## Входные данные

### GitHub Advisory

Источник:

<https://api.github.com/advisories/GHSA-wvqv-fj8w-qmhm>

Используемые поля:

- `ghsa_id`: `GHSA-wvqv-fj8w-qmhm`;
- `cve_id`: `CVE-2026-15307`;
- `source_code_location`: `https://github.com/django/django`;
- `published_at`: `2026-08-04T18:31:27Z`;
- `nvd_published_at`: `2026-08-04T17:16:46Z`;
- affected range: `< 5.2.17`;
- `first_patched_version`: `5.2.17`.

Запись также содержит другую affected branch с fixed version `6.0.8`; полный конвейер должен сохранить все ranges.

### OSV

Источник:

<https://api.osv.dev/v1/vulns/GHSA-wvqv-fj8w-qmhm>

OSV подтверждает:

- aliases, включая `CVE-2026-15307` и `PYSEC-2026-4035`;
- PyPI package `pkg:pypi/django`;
- ecosystem range с `introduced: 0` и `fixed: 5.2.17`;
- отдельный range с `introduced: 6.0a1` и `fixed: 6.0.8`.

### deps.dev

Источник:

<https://api.deps.dev/v3/systems/pypi/packages/django/versions/5.2.17>

Используемые поля:

- `publishedAt`: `2026-08-04T15:03:59Z`;
- source repository: `https://github.com/django/django`;
- `relationProvenance`: `UNVERIFIED_METADATA`.

## Расчёт

Для выбранной GHSA publication timestamp:

```text
fixed_release_at   = 2026-08-04T15:03:59Z
ghsa_published_at  = 2026-08-04T18:31:27Z
signed delta       = -3 часа 27 минут 28 секунд
delta_hours        ≈ -3.458
```

Пример нормализованного результата:

```json
{
  "package": "pkg:pypi/django",
  "vulnerability": "CVE-2026-15307",
  "affected_range": "< 5.2.17",
  "fixed_version": "5.2.17",
  "fixed_release_at": "2026-08-04T15:03:59Z",
  "ghsa_published_at": "2026-08-04T18:31:27Z",
  "delta_hours": -3.458,
  "classification": "fix_available_before_ghsa_publication",
  "mapping_method": "GHSA first_patched_version + registry publishedAt",
  "repository_mapping_provenance": "UNVERIFIED_METADATA"
}
```

## Результат реализованного конвейера

При полном срезе дополнительно получен `6.0.8` с `publishedAt = 2026-08-04T15:03:35Z`. Он оказался на 24 секунды раньше `5.2.17`, поэтому primary aggregation выбрал именно его:

```text
fixed_version:       6.0.8
fixed_release_at:    2026-08-04T15:03:35Z
signed delta:        -12 472 секунды
classification:      fix_before_publication
```

Оба branch-level диапазона сохранены в профиле. Значение `-3.458` часа выше относится только к ветке `5.2.17`, а не к earliest release по всем веткам.

## Корректная интерпретация

Исправленный релиз был доступен до публикации GHSA. Это совместимо со скоординированным раскрытием.

Некорректные выводы:

- «время исправления составило минус 3.458 часа»;
- «maintainers отреагировали мгновенно»;
- «GHSA timestamp всегда является первым публичным раскрытием»;
- «связь Django с репозиторием подтверждена attestation».

При использовании `nvd_published_at` получится другая signed delta. Поэтому primary date source фиксируется в протоколе, а альтернативные даты используются в sensitivity analysis.

## Что должен проверить конвейер

1. Сохранить обе affected branches, а не только `5.2.17`.
2. Получить registry timestamps для всех relevant fixed versions.
3. Выбрать earliest verified fixed release только на этапе primary aggregation.
4. Сохранить GHSA, NVD и другие timestamps раздельно.
5. Классифицировать исправление как доступное до публикации.
6. Не включать отрицательную duration напрямую в post-publication survival model.
7. Сохранить provenance связи package–repository.
8. Сохранить raw response hashes и source URLs.

## Исследовательское значение примера

Пример демонстрирует, что простая формула `fixed - disclosed` недостаточна. Необходимы:

- явная временная модель;
- patch-at-publication outcome;
- post-publication delay для оставшихся записей;
- censoring;
- sensitivity к источнику даты;
- проверка mappings и provenance.
