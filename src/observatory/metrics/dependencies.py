from __future__ import annotations

from typing import Any

import networkx as nx
from packageurl import PackageURL

from observatory.errors import SnapshotError
from observatory.schemas import DepsDevDependencyGraph, DepsDevVersion, DepsDevVersionKey


def version_purl(key: DepsDevVersionKey) -> str:
    return PackageURL(type=key.system.lower(), name=key.name, version=key.version).to_string()


def analyze_dependency_graph(
    source: DepsDevDependencyGraph,
    versions: dict[int, DepsDevVersion | None],
) -> dict[str, Any]:
    if not source.nodes:
        raise SnapshotError("Cannot analyze a dependency graph without nodes")

    graph = nx.DiGraph()
    graph.add_nodes_from(range(len(source.nodes)))
    for position, edge in enumerate(source.edges):
        if edge.fromNode >= len(source.nodes) or edge.toNode >= len(source.nodes):
            raise SnapshotError(f"Dependency graph edge {position} references a missing node")
        if not graph.has_edge(edge.fromNode, edge.toNode):
            graph.add_edge(edge.fromNode, edge.toNode, requirements=[])
        graph.edges[edge.fromNode, edge.toNode]["requirements"].append(edge.requirement)
    for _, _, data in graph.edges(data=True):
        data["requirements"].sort()

    depths = nx.single_source_shortest_path_length(graph, 0)
    centrality = nx.betweenness_centrality(graph, normalized=True)
    dependency_count = len(source.nodes) - 1
    nodes: list[dict[str, Any]] = []
    findings: list[dict[str, Any]] = []
    for index, node in enumerate(source.nodes):
        purl = version_purl(node.versionKey)
        version = versions.get(index)
        advisories = (
            sorted({item.get("id", "") for item in version.advisoryKeys if item.get("id")})
            if version is not None
            else []
        )
        descendants = nx.descendants(graph, index)
        nodes.append(
            {
                "node_index": index,
                "purl": purl,
                "system": node.versionKey.system.lower(),
                "name": node.versionKey.name,
                "version": node.versionKey.version,
                "depsdev_relation": node.relation,
                "bundled": node.bundled,
                "depth": depths.get(index),
                "reachable_from_root": index in depths,
                "resolution_errors": sorted(node.errors),
                "advisory_metadata_available": version is not None,
                "advisories": advisories,
                "in_degree": graph.in_degree(index),
                "out_degree": graph.out_degree(index),
                "reachable_node_count": len(descendants),
                "reachable_node_share": (
                    len(descendants) / dependency_count if dependency_count else 0.0
                ),
                "betweenness_centrality": centrality[index],
            }
        )
        for advisory_id in advisories:
            path: list[int] = []
            if index in depths:
                path = nx.shortest_path(graph, 0, index)
            findings.append(
                {
                    "advisory_id": advisory_id,
                    "scope": "root" if index == 0 else "dependency",
                    "target_node_index": index,
                    "target_purl": purl,
                    "reachable_from_root": bool(path),
                    "shortest_path_length": len(path) - 1 if path else None,
                    "path_nodes": [
                        {
                            "node_index": path_index,
                            "purl": version_purl(source.nodes[path_index].versionKey),
                        }
                        for path_index in path
                    ],
                    "path_edges": [
                        {
                            "from_node": start,
                            "to_node": end,
                            "requirements": graph.edges[start, end]["requirements"],
                        }
                        for start, end in zip(path, path[1:], strict=False)
                    ],
                }
            )

    nodes.sort(key=lambda node: (node["purl"], node["node_index"]))
    findings.sort(
        key=lambda finding: (
            finding["scope"] != "root",
            finding["target_purl"],
            finding["target_node_index"],
            finding["advisory_id"],
        )
    )
    edges = [
        {
            "from_node": edge.fromNode,
            "to_node": edge.toNode,
            "from_purl": version_purl(source.nodes[edge.fromNode].versionKey),
            "to_purl": version_purl(source.nodes[edge.toNode].versionKey),
            "requirement": edge.requirement,
        }
        for edge in source.edges
    ]
    edges.sort(
        key=lambda edge: (
            edge["from_node"],
            edge["to_node"],
            edge["requirement"],
        )
    )
    root_advisories = sum(item["scope"] == "root" for item in findings)
    dependency_advisories = len(findings) - root_advisories
    return {
        "root": {
            "purl": version_purl(source.nodes[0].versionKey),
            "node_index": 0,
        },
        "metrics": {
            "node_count": len(source.nodes),
            "edge_count": len(source.edges),
            "direct_dependency_count": sum(
                index != 0 and depths.get(index) == 1 for index in range(len(source.nodes))
            ),
            "transitive_dependency_count": sum(
                index != 0 and depths.get(index, 0) > 1 for index in range(len(source.nodes))
            ),
            "unreachable_dependency_count": sum(
                index != 0 and index not in depths for index in range(len(source.nodes))
            ),
            "max_depth": max(depths.values(), default=0),
            "root_advisory_count": root_advisories,
            "dependency_advisory_count": dependency_advisories,
            "dependency_nodes_with_advisories": sum(
                bool(node["advisories"]) for node in nodes if node["node_index"] != 0
            ),
            "unavailable_advisory_metadata_count": sum(
                not node["advisory_metadata_available"] for node in nodes
            ),
        },
        "nodes": nodes,
        "edges": edges,
        "vulnerable_paths": findings,
    }
