# Dependency graph и vulnerable paths

## Назначение

`obs graph` строит воспроизводимый профиль одной **точно указанной PyPI package version**. Он отвечает на вопросы:

- какие прямые и транзитивные версии выбрал deps.dev;
- насколько глубоко расположен компонент;
- какие узлы связывают кратчайшие dependency paths;
- до каких версий с известными deps.dev advisories есть кратчайший путь от корня.

Это не поиск неизвестных уязвимостей и не единый security score. Наличие пути не доказывает, что уязвимый код вызывается или эксплуатируем.

## Запуск

```bash
make setup

# Live collection + analysis
uv run --no-sync obs graph --package pkg:pypi/django@5.2.16

# Тот же сценарий через Makefile
make graph

# Offline rebuild из выбранного immutable snapshot
uv run --no-sync obs graph \
  --package pkg:pypi/django@5.2.16 \
  --run-id 20261127T095057-3c151a0d3206

# Offline rebuild последнего graph snapshot
make reproduce-graph

# Продолжить незавершённый collection без повторных запросов сохранённых records
uv run --no-sync obs graph --package pkg:pypi/django@5.2.16 --resume
```

`--run-id` и `--resume` взаимоисключаемы. Другой raw catalog или report path задаются через `--raw-dir` и `--output`. По умолчанию raw responses сохраняются в `data/graph/raw`, отчёт — в `data/reports/<package>-dependency-graph.json`.

Snapshot привязан к normalized package URL и extractor version. Нельзя использовать snapshot другого пакета или продолжить его с другим input. При offline rebuild проверяются SHA-256 всех raw objects.

## Источники и семантика

Используются два разных метода [deps.dev API v3](https://docs.deps.dev/api/v3/):

1. [`GetDependencies`](https://docs.deps.dev/api/v3/#getdependencies) возвращает resolved `nodes` и `edges`. Первый node — root. Документированный target environment — generic 64-bit Linux без других установленных зависимостей.
2. `GetVersion` вызывается отдельно для каждой unique package version и возвращает `advisoryKeys`, известные для этой точной версии. Graph nodes сами по себе advisories не содержат.

Это **не lockfile и не environment конкретного приложения**. PyPI resolution может зависеть от Python version, platform, extras и constraints, которые generic graph не воспроизводит. Advisory aliases не объединяются: GHSA и PYSEC ID могут обозначать одну уязвимость и считаются отдельными advisory keys.

## Метрики

| Поле | Определение |
|---|---|
| `node_count`, `edge_count` | Число graph nodes и исходных dependency edges |
| `direct_dependency_count` | Не-root nodes с кратчайшей depth 1 |
| `transitive_dependency_count` | Не-root nodes с кратчайшей depth больше 1 |
| `unreachable_dependency_count` | Не-root nodes без направленного пути от root |
| `max_depth` | Максимальная кратчайшая направленная depth от root |
| `depth` | Кратчайшее число edges от root; `null` для unreachable node |
| `in_degree`, `out_degree` | Число unique incoming/outgoing neighbours в directed graph |
| `reachable_node_count` | Число других nodes, достижимых из данного node; при цикле может включать root |
| `reachable_node_share` | `reachable_node_count / (node_count - 1)`; для graph из одного node равна 0 |
| `betweenness_centrality` | Нормализованная directed betweenness NetworkX: доля кратчайших paths между другими nodes, проходящих через node |
| `root_advisory_count` | Advisory keys root package version, отдельно от dependencies |
| `dependency_advisory_count` | Число `(node, advisory ID)` pairs среди не-root nodes |

Duplicate package versions сохраняются как разные `node_index`, поскольку deps.dev допускает такие graphs. Parallel requirements сохраняются в `edges`; degree и shortest paths рассчитываются по unique neighbour pairs. Cycles не требуют специального обрезания и не приводят к бесконечному обходу.

`vulnerable_paths` содержит одну запись на `(node, advisory ID)`. `scope` различает `root` и `dependency`; `path_nodes` и `path_edges` позволяют восстановить путь, включая requirements. Для root path length равна 0. Unreachable advisory node сохраняется с пустым path и `reachable_from_root: false`, а не удаляется.

## Coverage и provenance

`resolution.complete` отражает отсутствие graph-level и node-level errors. `coverage.advisory_metadata_complete` отдельно показывает, получены ли version metadata для всех nodes. Общий `status` равен `partial`, если хотя бы одно из этих условий не выполнено. Числа partial graph нельзя выдавать за полный dependency inventory.

Для каждого source сохраняются record key, URL, retrieval timestamp, HTTP status, API version и raw SHA-256. `analysis_sha256` хэширует исследовательский результат без run-specific provenance; `snapshot.manifest_sha256` связывает отчёт с manifest. Offline replay одного snapshot даёт byte-identical JSON.

## Проверенный Django 5.2.16 example

Snapshot `20261127T095057-3c151a0d3206` получен из live deps.dev API:

```text
Status:                         complete
Nodes / edges:                  3 / 2
Direct / transitive:            2 / 0
Resolved direct dependencies:   asgiref 3.13.0, sqlparse 0.6.1
Max depth:                      1
Root advisory keys:             4
Dependency advisory keys:       0
Advisory metadata coverage:     3 / 3
```

Root advisory IDs: `GHSA-q238-5cxm-5c9h`, `GHSA-wvqv-fj8w-qmhm`, `PYSEC-2026-3717`, `PYSEC-2026-4035`. Ноль dependency advisory keys в этом источнике и snapshot не означает, что зависимости безопасны. Один Django graph не является ecosystem-wide исследовательской выборкой.

Проверки: `make test-graph` включает известные metric values, `A → B → C` с циклом `A ↔ B`, root/dependency separation, duplicate versions, partial coverage, resume, offline replay и raw tamper detection.

## За пределами текущего milestone

- declared/locked graph из lockfile конкретного приложения;
- OSV-Scanner integration;
- сохранение graph в общий study SQLite/Parquet dataset;
- Web/TUI visualization и сравнение graphs;
- зависимость от historical package state на дату прошлого advisory;
- статистические выводы о systemic risk по одному graph.
