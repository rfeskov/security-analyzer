# Данные проекта

Эта директория предназначена для локальных и публикуемых отдельно исследовательских данных. Содержимое, кроме данного README, игнорируется Git по умолчанию.

## Целевая структура

```text
data/
├── raw/                 Immutable API responses и collection manifests
├── graph/raw/           Отдельные immutable deps.dev graph snapshots
├── observatory.sqlite   Нормализованная база
├── processed/           Versioned Parquet tables
├── validation/          Manual labels и validation summaries
├── reports/             HTML/JSON reports и figures
└── manifests/           Dataset manifests и checksums
```

Эти каталоги создаются реализацией по мере необходимости.

## Правила

- Не коммитить токены, cookies, Authorization headers и приватные данные.
- Не запускать код анализируемых проектов для получения данных.
- Не перезаписывать raw snapshot при повторном collection run.
- Сохранять source URL, retrieval timestamp, source/API version и SHA-256.
- Не считать live API повторением frozen dataset: внешние записи изменяются.
- Каждый processed dataset связывать с source commit, research config hash и raw manifest hash.
- В dataset manifest включать список files, schema versions, row counts и checksums.
- Перед публикацией данных проверить лицензии источников и допустимость redistribution.
- Публиковать минимально необходимые contributor identifiers; рассмотреть псевдонимизацию для воспроизводимых aggregates.

## Версионирование

На начальном этапе используются immutable manifests и hashes. DVC добавляется только при реальной необходимости управления большими snapshots и remote storage.

Итоговый research release должен содержать либо raw snapshot, либо документированный способ получения разрешённого к redistribution эквивалента, достаточного для повторения processed tables и statistical analysis.
