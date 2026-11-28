# Определения метрик и событий

Все определения являются versioned research definitions. Изменение правила требует новой версии metric extractor и повторного формирования processed tables.

## 1. Общие правила

- Время хранится в UTC.
- `NULL` означает отсутствие значения, а не ноль.
- `unknown`, `not_collected`, `not_applicable` и `not_found` различаются.
- Каждая метрика имеет `metric_version`, временное окно и provenance.
- Любая агрегация сопровождается числом входных наблюдений и coverage.

## 2. Maintenance metrics

### Contributor unit

Первичная единица — нормализованный author identity, а не число уникальных email. Правила объединения identities версионируются.

GitHub login, email и display name не считаются автоматически одним человеком без доказательств. Автоматические и ручные identity maps сохраняются отдельно.

### Commit inclusion

Primary и sensitivity definitions должны явно указывать:

- учитываются ли merge commits;
- как обрабатываются bots;
- используется author date или committer date;
- какие ветки входят;
- как обрабатываются duplicate commits.

Для основной временной привязки используется одно заранее выбранное Git timestamp; альтернативное поле сохраняется для audit.

### Commit share

Для проекта \(p\), окна \([a,b)\) и identity \(i\):

\[
s_{i,p,a,b}=\frac{c_{i,p,a,b}}{\sum_j c_{j,p,a,b}}.
\]

Если знаменатель равен нулю, метрика не определена, а не равна нулю.

### Herfindahl–Hirschman Index

\[
HHI_{p,a,b}=\sum_{i=1}^{n}s_{i,p,a,b}^2.
\]

- `1.0` — вся учтённая активность принадлежит одной identity.
- Значение сравнивается вместе с числом contributors и commit count.
- Нормализованный HHI может использоваться в sensitivity analysis, но не заменяет primary definition молча.

Primary window для remediation observation: `[disclosure - 365 days, disclosure)`.

### Top-1 и Top-5 share

\[
TopK=\sum_{i\in K\ largest}s_i.
\]

При числе contributors меньше \(K\), сумма берётся по всем доступным identities; это должно быть видно из `contributor_count`.

### Active contributors

Число нормализованных identities с ненулевым числом included commits в окне. Другие определения активности, например PR/review activity, должны иметь отдельные имена.

### Contributors-to-50%

Минимальное число identities, чьи доли в совокупности покрывают не менее 50% included commits после сортировки по убыванию.

Это воспроизводимая concentration metric, а не буквальное утверждение, что проект прекратит существование после ухода этих людей. Sensitivity threshold: 80%.

## 3. Remediation metrics

### Vulnerability identity

Сохраняются canonical record и все aliases:

- GHSA;
- CVE;
- OSV;
- PYSEC и другие источники.

Deduplication выполняется по alias graph с сохранением правила и исходных IDs. Конфликтующие affected ranges не перезаписываются.

### Fixed release

`fixed_release` — опубликованная в package registry версия, соответствующая `fixed` event или `first_patched_version` для affected range.

Необходимы:

- package purl;
- affected range;
- fixed version;
- registry `publishedAt`;
- source URL;
- mapping method;
- validation status.

Commit/tag timestamp не заменяет registry release timestamp при измерении доступности пользователям.

### Signed release delta

\[
T_{release}=t_{fixed\ release}-t_{publication}.
\]

Классификация:

| Условие | Classification |
|---|---|
| Fixed release предшествует publication | `fix_before_publication` |
| Fixed release совпадает с publication в заданной точности | `fix_at_publication` |
| Fixed release позже publication | `fix_after_publication` |
| Fixed version известна, но timestamp отсутствует | `fixed_release_time_unknown` |
| Исправление не найдено к observation end | `unfixed_at_observation_end` |
| Связь не прошла проверку | `mapping_unvalidated` |

Отрицательная delta сохраняется и не используется напрямую как duration в survival model.

### Patch available at publication

Бинарный результат: существует ли хотя бы один verified fixed release с `publishedAt <= publication timestamp`.

Если данные недостаточны, результат `unknown`, а не `false`.

### Post-publication fix delay

Для уязвимостей без fixed release к publication:

- event: первый verified fixed release после publication;
- duration: `fixed_release_at - publication_at`;
- censoring: `observation_end` при отсутствии event.

### Несколько affected ranges

Primary project-level event — earliest verified fixed release среди affected ranges. Все branch-level events сохраняются. Альтернативные агрегации допускаются только как заранее названные sensitivity analyses.

## 4. Security practice metrics

Возможные индикаторы:

- наличие SECURITY.md на исторический commit;
- documented private reporting channel;
- code review/branch protection evidence;
- release signing;
- SAST/fuzzing checks;
- dependency update automation;
- attestations/provenance.

Для каждого индикатора хранятся:

- `check_name`;
- `value` или `unknown/not_applicable`;
- `observed_at` или historical commit;
- `scanner_name` и `scanner_version`;
- `source_url`;
- `raw_object_sha256`.

Aggregate Scorecard score не является ground truth и не заменяет отдельные значения.

## 5. Dependency metrics

### Типы графов

- `declared`: требования из manifest;
- `resolved`: разрешение deps.dev или другого resolver;
- `locked`: версии из lockfile приложения.

Метрики из разных типов графов нельзя смешивать без явного флага.

### Базовые показатели

- direct dependency count;
- unique transitive dependency count;
- maximum/median dependency depth;
- dependencies with known advisories;
- vulnerable dependency paths;
- pinned/unpinned declared requirements;
- dependency update snapshots;
- repository/maintenance coverage.

Отсутствие advisory record не означает отсутствие уязвимости.

### Paths

`vulnerable_path` — последовательность versioned package nodes от root до узла, которому сопоставлена advisory. Сохраняются все или top-k paths по заранее заданному правилу, а не только кратчайший без оговорки.

### Centrality

Betweenness, in-degree, reachability и другие показатели вычисляются на явно versioned graph snapshot. Направление рёбер и веса фиксируются в data dictionary.

Для исследования будущего impact граф должен предшествовать событию. Связь centrality с показателем, вычисленным из того же итогового графа, не представляется как независимое прогнозное доказательство.

## 6. Coverage metrics

Каждый профиль и cohort report содержит:

- долю проектов с подтверждённым repository mapping;
- долю advisories с fixed version;
- долю fixed versions с release timestamp;
- долю vulnerabilities с exposure window;
- missingness по security practices;
- число и причины exclusions;
- долю manually validated mappings.

Coverage сообщается вместе с результатами, чтобы отличить свойство проекта от ограничения источника.
