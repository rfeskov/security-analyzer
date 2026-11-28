# Границы продукта и пользовательские сценарии

## Продуктовая идея

OpenSource Security Observatory объединяет исследовательский конвейер, профиль проекта, анализ зависимостей и продольные снимки в один модульный монолит. Общими являются:

- конфигурация;
- коллекторы;
- immutable raw storage;
- нормализованная база;
- определения метрик;
- provenance;
- правила валидации.

Режимы отличаются только составом входных данных и представлением результатов.

## Сценарий 1. Исследовательская выборка

**Вход:** конфигурация ecosystem, периода, правил выборки и список пар package–repository.

**Обработка:**

1. Собрать исходные ответы и Git history.
2. Нормализовать aliases, версии, identities и affected ranges.
3. Рассчитать project windows и remediation observations.
4. Проверить полноту и качество.
5. Сформировать Parquet tables.
6. Выполнить статистический анализ.

**Результат:** датасет, quality report, статистические таблицы, графики, manifest и research report.

## Сценарий 2. Профиль одного проекта

**Вход:** URL репозитория и, при наличии, Package URL.

**Результат:**

- покрытие данных;
- maintenance indicators;
- advisories и fixed releases;
- security practice checks;
- dependency indicators;
- доказательства для каждого показателя;
- ограничения интерпретации.

Профиль не должен выдавать единый непрозрачный «security score». Отсутствие advisories не отображается как доказанная безопасность.

## Сценарий 3. Dependency risk analysis

Различаются три вида входных данных:

- **declared dependencies** — ограничения из manifest;
- **resolved dependencies** — обобщённое разрешение deps.dev;
- **locked dependencies** — конкретные версии из lockfile приложения.

**Результат:**

- граф;
- прямые и транзитивные зависимости;
- пути от root до компонентов с advisories;
- глубина и centrality;
- maintenance indicators, если их удалось получить;
- источник и способ разрешения каждого ребра.

## Сценарий 4. Продольные снимки

Повторные запуски не перезаписывают raw history. Снимки позволяют исследовать:

- изменение концентрации contributors;
- появление security policy;
- изменение dependency graph;
- динамику доступности исправлений.

Текущие API-ответы не считаются историческими снимками. Для исторического анализа используются данные, которые действительно относятся к соответствующему моменту времени.

## MVP

В MVP входят:

- PyPI и GitHub;
- Git history;
- GHSA, OSV и deps.dev;
- HHI, Top-1, Top-5, active contributors, contributors-to-50%;
- affected ranges и fixed releases;
- patch-at-publication и post-publication delay;
- right censoring;
- SQLite и Parquet;
- JSON/HTML profile;
- базовый статистический отчёт;
- unit, contract, integration и E2E tests;
- воспроизводимый synthetic example.

В MVP не входят:

- все ecosystems;
- PostgreSQL;
- пользователи и авторизация;
- микросервисы;
- Kubernetes;
- машинное обучение;
- непрерывный сервис;
- сложный frontend.

## Итоговая версия

После проверки методологии добавляются:

- dependency graph;
- OpenSSF Scorecard checks;
- исторические project snapshots;
- расширенная ручная валидация;
- survival and robustness analysis;
- Streamlit dashboard;
- frozen dataset archive и reproduction package.

## Нецели

Проект не обещает:

- обнаруживать неизвестные уязвимости;
- доказывать эксплуатируемость;
- измерять полную безопасность одним числом;
- определять реальные полномочия maintainers только по коммитам;
- устанавливать причинность по наблюдательным данным без специального дизайна;
- считать отсутствие записи отсутствием риска.
