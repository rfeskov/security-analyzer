# Источники данных, ограничения и связанные работы

## Назначение

Документ фиксирует, какие задачи выполняет каждый источник и какие ограничения необходимо учитывать при реализации. Перед разработкой коллекторов следует повторно проверить актуальные API contracts и условия использования.

## Источники

| Источник | Роль в проекте | Основные ограничения |
|---|---|---|
| [GitHub Global Advisories API](https://docs.github.com/en/rest/security-advisories/global-advisories) | Фильтрация по ecosystem/package, publication dates, severity, affected ranges, `first_patched_version`, references | GHSA publication не равна автоматически первому публичному раскрытию; fixed version может отсутствовать |
| [OSV API](https://google.github.io/osv.dev/api/) | Query по version/commit, aliases, affected ranges, `introduced`/`fixed` | Пустой ответ не доказывает отсутствие уязвимостей; источники имеют разное покрытие |
| [OSV query endpoint](https://google.github.io/osv.dev/post-v1-query/) | Package version, purl и commit queries | Требуется pagination; query semantics и version normalization должны сохраняться |
| [deps.dev API v3](https://docs.deps.dev/api/v3/) | Versions, registry publication timestamps, advisories, requirements, project-package mappings | Некоторые repository links получены из `UNVERIFIED_METADATA`; покрытие зависит от ecosystem |
| [deps.dev GetDependencies](https://docs.deps.dev/api/v3/#getdependencies) | Resolved dependency graph | Для npm, Cargo, Maven и PyPI; обобщённая 64-bit Linux resolution, не обязательно граф конкретного приложения |
| Git и GitHub API | Commits, contributors, PR/reviews, repository files, releases | Identity ambiguity, bots, API limits, различие author/committer/release dates |
| [OpenSSF Scorecard](https://github.com/ossf/scorecard) | Security practice checks | Эвристики и false positives/negatives; aggregate не является ground truth |
| [OSV-Scanner](https://google.github.io/osv-scanner/) | Готовое сопоставление project dependencies с OSV | Не заменяет research dataset, maintenance analysis и provenance конвейер |
| NVD | Дополнительные CVE timestamps, severity и references | Не выбирается основным package/version matching механизмом для MVP |

## GitHub rate limits

Согласно [официальной документации](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api), проверенной при подготовке спецификации:

- базовый unauthenticated limit — 60 requests/hour;
- базовый authenticated personal limit — 5000 requests/hour;
- существуют secondary rate limits и отдельные ограничения search/compute.

Реализация должна:

- читать актуальные `x-ratelimit-*` response headers;
- обрабатывать `403`, `429` и `Retry-After`;
- применять bounded concurrency и backoff;
- поддерживать conditional requests, caching и resume;
- использовать Git clone для commit history вместо REST per-commit collection;
- не обходить ограничения.

Числа перепроверяются перед реализацией и не зашиваются в бизнес-логику как неизменные константы.

## GHSA и OSV

GHSA удобен для первичного получения package-level advisories и `first_patched_version`. OSV добавляет:

- нормализованные aliases;
- machine-readable affected ranges;
- ecosystem и GIT events;
- ссылки на исходные records.

При расхождениях:

- обе версии записи сохраняются;
- конфликт получает validation status;
- нельзя silently выбирать источник с более удобной датой;
- withdrawn record не включается как обычная подтверждённая уязвимость.

## deps.dev

Особенно полезны:

- `GetPackage` — версии и `publishedAt`;
- `GetVersion` — release metadata, advisories, attestations и related projects;
- `GetDependencies` — resolved graph;
- `GetProjectPackageVersions` — известные mappings package versions к project.

`relatedProjects[].relationProvenance` необходимо переносить в исследовательскую базу. Связь `UNVERIFIED_METADATA` нельзя отображать как криптографически подтверждённую.

Для dependency module `GetDependencies` и `GetVersion` выполняют разные роли: первый возвращает resolved nodes/edges, второй — `advisoryKeys` точной версии. Коллектор сохраняет оба типа raw responses. Generic 64-bit Linux graph не подменяет lockfile приложения; graph-level/node-level errors и отсутствие version metadata делают coverage явно partial.

## Scorecard

На момент подготовки спецификации README Scorecard сообщает о еженедельных precomputed scans и отсутствии некоторых дорогих checks в REST results, включая `CI-Tests`, `Contributors` и `Dependency-Update-Tool`.

Следствия:

- сохранять отдельные checks и reasons;
- фиксировать source, scanner version и observed_at;
- не считать отсутствующую проверку проваленной;
- не переносить текущий snapshot на прошлые события без исторического обоснования;
- не использовать aggregate score как полную меру безопасности.

## Практический пример источников

Реальный разбор Django находится в [examples/django-remediation.md](examples/django-remediation.md). Он показывает:

- GHSA fixed version;
- OSV aliases/ranges;
- deps.dev registry timestamp;
- отрицательную signed delta;
- `UNVERIFIED_METADATA` repository mapping.

## Связанная исследовательская работа

Liu et al., **“An Empirical Study on Vulnerability Disclosure Management of Open Source Software Systems”**, ACM TOSEM, 2025:

- [DOI: 10.1145/3716822](https://doi.org/10.1145/3716822);
- [replication package](https://github.com/MapleQwQ/Empirical-on-Vulnerability-in-OSS).

Работа охватывает 21 501 уязвимость и 8 073 GitHub-проекта, а также practitioner survey. Поэтому простое повторение сбора CVE, security policies и disclosure practices не является достаточной новизной.

Потенциальное отличие данного проекта:

- lagged maintenance metrics;
- release-level availability outcomes;
- two-part patch-at/disclosure-delay model;
- right censoring;
- provenance;
- отдельная measurement validation;
- dependency graph как временная, а не тавтологическая метрика.

Это не гарантия новизны. Перед фиксацией диссертационной темы требуется полноценный literature review, включая работы по contributor concentration, truck factor, vulnerability lifecycle и dependency centrality.

## Лицензии и этика

Перед публикацией dataset необходимо проверить:

- условия API и лицензии каждого источника;
- допустимость redistribution raw responses;
- объём публикуемых author identities и персональных данных;
- ссылки/attribution;
- возможность публикации только производных агрегатов вместо полных raw records.

Токены, приватные сведения и security reports вне публичных источников не собираются.
