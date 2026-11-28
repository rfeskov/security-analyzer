from __future__ import annotations

import json
from pathlib import Path

import pytest

from observatory.collectors.depsdev import (
    GRAPH_PROJECT_ID,
    graph_source_id,
    version_record_key,
    version_source_id,
)
from observatory.dependency_graph import build_graph_document, graph_fingerprint
from observatory.errors import ConfigurationError, SnapshotError
from observatory.normalization.packages import normalize_versioned_purl
from observatory.schemas import DepsDevVersionKey
from observatory.storage.raw import RawStore

PURL = "pkg:pypi/a@1.0.0"
NODES = [
    {
        "versionKey": {"system": "PYPI", "name": "a", "version": "1.0.0"},
        "relation": "SELF",
        "bundled": False,
        "errors": [],
    },
    {
        "versionKey": {"system": "PYPI", "name": "b", "version": "1.0.0"},
        "relation": "DIRECT",
        "bundled": False,
        "errors": [],
    },
    {
        "versionKey": {"system": "PYPI", "name": "c", "version": "2.0.0"},
        "relation": "INDIRECT",
        "bundled": False,
        "errors": [],
    },
]
EDGES = [
    {"fromNode": 0, "toNode": 1, "requirement": ">=1"},
    {"fromNode": 1, "toNode": 2, "requirement": ">=2"},
    {"fromNode": 1, "toNode": 0, "requirement": ">=1"},
]


def seed_graph(
    root: Path,
    *,
    nodes: list[dict] | None = None,
    edges: list[dict] | None = None,
    graph_error: str = "",
    missing_metadata: int | None = None,
) -> RawStore:
    store = RawStore.start(root, graph_fingerprint(PURL))
    graph_nodes = nodes if nodes is not None else NODES
    store.put_json(
        record_type="depsdev_graph",
        project_id=GRAPH_PROJECT_ID,
        source_id=graph_source_id(PURL),
        source_url="https://api.deps.dev/graph",
        value={
            "nodes": graph_nodes,
            "edges": EDGES if edges is None else edges,
            "error": graph_error,
        },
        http_status=200,
        api_version="3",
    )
    advisories = [{"id": "GHSA-ROOT"}, {"id": "GHSA-C"}, {"id": "GHSA-C"}]
    for index, node in enumerate(graph_nodes):
        raw_key = node["versionKey"]
        key = DepsDevVersionKey.model_validate(raw_key)
        source_id = version_source_id(key)
        if store.has(version_record_key(key)):
            continue
        status = 404 if index == missing_metadata else 200
        store.put_json(
            record_type="depsdev_graph_version",
            project_id=GRAPH_PROJECT_ID,
            source_id=source_id,
            source_url=f"https://api.deps.dev/versions/{index}",
            value={
                "versionKey": raw_key,
                "advisoryKeys": [] if index == 1 else [advisories[index]],
            },
            http_status=status,
            api_version="3",
        )
    return store


def node(document: dict, name: str) -> dict:
    return next(item for item in document["nodes"] if item["name"] == name)


def test_known_metrics_and_paths_with_cycle(tmp_path):
    document = build_graph_document(PURL, seed_graph(tmp_path))

    assert document["status"] == "complete"
    assert document["metrics"] == {
        "node_count": 3,
        "edge_count": 3,
        "direct_dependency_count": 1,
        "transitive_dependency_count": 1,
        "unreachable_dependency_count": 0,
        "max_depth": 2,
        "root_advisory_count": 1,
        "dependency_advisory_count": 1,
        "dependency_nodes_with_advisories": 1,
        "unavailable_advisory_metadata_count": 0,
    }
    assert node(document, "a")["depth"] == 0
    assert node(document, "b")["depth"] == 1
    assert node(document, "b")["betweenness_centrality"] == 0.5
    assert node(document, "c")["depth"] == 2
    assert node(document, "c")["advisories"] == ["GHSA-C"]

    root_path, dependency_path = document["vulnerable_paths"]
    assert root_path["scope"] == "root"
    assert root_path["shortest_path_length"] == 0
    assert dependency_path["advisory_id"] == "GHSA-C"
    assert dependency_path["scope"] == "dependency"
    assert [step["node_index"] for step in dependency_path["path_nodes"]] == [0, 1, 2]
    assert dependency_path["path_edges"] == [
        {"from_node": 0, "to_node": 1, "requirements": [">=1"]},
        {"from_node": 1, "to_node": 2, "requirements": [">=2"]},
    ]
    assert all(
        source["raw_sha256"] and source["source_url"] for source in document["snapshot"]["sources"]
    )


def test_graph_and_advisory_completeness_are_separate(tmp_path):
    document = build_graph_document(
        PURL,
        seed_graph(tmp_path, graph_error="Unresolved requirement", missing_metadata=2),
    )

    assert document["status"] == "partial"
    assert document["resolution"]["complete"] is False
    assert document["coverage"]["advisory_metadata_complete"] is False
    assert document["coverage"]["available_version_metadata_count"] == 2
    assert document["metrics"]["unavailable_advisory_metadata_count"] == 1
    assert [path["advisory_id"] for path in document["vulnerable_paths"]] == ["GHSA-ROOT"]


def test_duplicate_versions_keep_distinct_nodes_and_share_evidence(tmp_path):
    nodes = [NODES[0], NODES[1], NODES[1]]
    document = build_graph_document(
        PURL,
        seed_graph(
            tmp_path,
            nodes=nodes,
            edges=[
                {"fromNode": 0, "toNode": 1, "requirement": ">=1"},
                {"fromNode": 0, "toNode": 2, "requirement": "<2"},
            ],
        ),
    )

    assert document["metrics"]["node_count"] == 3
    assert document["metrics"]["direct_dependency_count"] == 2
    assert [item["node_index"] for item in document["nodes"] if item["name"] == "b"] == [1, 2]
    assert len(document["snapshot"]["sources"]) == 3


def test_invalid_edge_is_rejected(tmp_path):
    store = seed_graph(tmp_path, edges=[{"fromNode": 0, "toNode": 99, "requirement": ""}])
    with pytest.raises(SnapshotError, match="missing node"):
        build_graph_document(PURL, store)


def test_offline_analysis_is_deterministic(tmp_path):
    store = seed_graph(tmp_path)
    first = build_graph_document(PURL, store)
    second = build_graph_document(PURL, store)
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)


def test_versioned_purl_is_strictly_scoped():
    assert normalize_versioned_purl("pkg:pypi/Django@5.2.16") == "pkg:pypi/django@5.2.16"
    with pytest.raises(ConfigurationError, match="exact package version"):
        normalize_versioned_purl("pkg:pypi/django")
    with pytest.raises(ConfigurationError, match="must not include"):
        normalize_versioned_purl("pkg:pypi/django@5.2.16?extra=test")
