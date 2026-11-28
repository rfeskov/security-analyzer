from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from observatory.collectors.depsdev import (
    collect_dependency_graph,
    graph_record_key,
    version_record_key,
)
from observatory.collectors.http import HttpClient
from observatory.errors import ConfigurationError, SnapshotError
from observatory.metrics.dependencies import analyze_dependency_graph, version_purl
from observatory.normalization.packages import normalize_versioned_purl, package_name
from observatory.schemas import DepsDevDependencyGraph, DepsDevVersion
from observatory.storage.raw import RawEntry, RawStore, latest_snapshot, read_manifest

GRAPH_EXTRACTOR_VERSION = "depsdev-resolved-v1"


@dataclass(frozen=True)
class GraphReportResult:
    run_id: str
    path: Path
    nodes: int
    root_advisories: int
    dependency_advisories: int
    complete: bool


def graph_fingerprint(purl: str) -> str:
    value = json.dumps(
        {"package": purl, "api_version": "3", "extractor": GRAPH_EXTRACTOR_VERSION},
        sort_keys=True,
    ).encode()
    return hashlib.sha256(value).hexdigest()


def open_graph_store(raw_dir: Path, purl: str, run_id: str) -> RawStore:
    fingerprint = graph_fingerprint(purl)
    if run_id == "latest":
        actual_run_id, entries = latest_snapshot(raw_dir, verify=True)
    else:
        if Path(run_id).name != run_id or run_id in {".", ".."}:
            raise ConfigurationError("Invalid graph snapshot run ID")
        actual_run_id = run_id
        entries = read_manifest(raw_dir, run_id, verify=True)
    if any(entry.config_fingerprint != fingerprint for entry in entries):
        raise SnapshotError("Graph snapshot belongs to a different package or extractor version")
    return RawStore(
        raw_dir,
        actual_run_id,
        fingerprint,
        {entry.record_key: entry for entry in entries},
    )


def build_graph_document(purl: str, store: RawStore) -> dict[str, Any]:
    if not store.has(graph_record_key(purl)):
        raise SnapshotError("Graph response is missing; rerun obs graph with --resume")
    graph_entry = store.get(graph_record_key(purl))
    try:
        source = DepsDevDependencyGraph.model_validate_json(store.read(graph_entry))
    except ValidationError as exc:
        raise SnapshotError(f"Invalid saved dependency graph: {exc}") from exc
    if not source.nodes or source.nodes[0].relation != "SELF":
        raise SnapshotError("Saved dependency graph has no valid root node")
    if version_purl(source.nodes[0].versionKey) != purl:
        raise SnapshotError("Saved dependency graph root differs from the requested package")

    versions: dict[int, DepsDevVersion | None] = {}
    version_entries: dict[str, RawEntry] = {}
    coverage_errors: list[str] = []
    for index, node in enumerate(source.nodes):
        entry = store.get(version_record_key(node.versionKey))
        key = version_record_key(node.versionKey)
        if key not in version_entries:
            version_entries[key] = entry
        if entry.http_status == 404:
            versions[index] = None
            coverage_errors.append(
                f"Advisory metadata unavailable for {version_purl(node.versionKey)}: HTTP 404"
            )
            continue
        if entry.http_status != 200:
            versions[index] = None
            coverage_errors.append(
                f"Advisory metadata unavailable for {version_purl(node.versionKey)}: "
                f"HTTP {entry.http_status}"
            )
            continue
        try:
            version = DepsDevVersion.model_validate_json(store.read(entry))
        except ValidationError as exc:
            raise SnapshotError(f"Invalid saved version metadata for {key}: {exc}") from exc
        if version_purl(version.versionKey) != version_purl(node.versionKey):
            raise SnapshotError(f"Version metadata identity mismatch for {key}")
        versions[index] = version

    analysis = analyze_dependency_graph(source, versions)
    resolution_errors = ([source.error] if source.error else []) + [
        f"{version_purl(node.versionKey)}: {error}"
        for node in source.nodes
        for error in node.errors
    ]
    graph_complete = not resolution_errors
    advisory_complete = not coverage_errors
    document: dict[str, Any] = {
        "schema_version": "1.0",
        "extractor_version": GRAPH_EXTRACTOR_VERSION,
        "input_purl": purl,
        **analysis,
        "status": "complete" if graph_complete and advisory_complete else "partial",
        "resolution": {
            "kind": "deps.dev resolved dependency graph",
            "platform": "generic 64-bit Linux",
            "complete": graph_complete,
            "errors": resolution_errors,
        },
        "coverage": {
            "advisory_metadata_complete": advisory_complete,
            "version_node_count": len(source.nodes),
            "available_version_metadata_count": len(source.nodes) - len(coverage_errors),
            "errors": coverage_errors,
        },
        "limitations": [
            "This is a deps.dev generic resolution, not an application lockfile or environment.",
            "Advisories come from GetVersion advisoryKeys for each exact resolved version.",
            "No advisory is not proof of security; a graph path is not proof of exploitability.",
        ],
    }
    document["analysis_sha256"] = hashlib.sha256(
        json.dumps(document, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    evidence_entries = [graph_entry, *version_entries.values()]
    document["snapshot"] = {
        "run_id": store.run_id,
        "manifest_sha256": hashlib.sha256(store.manifest_path.read_bytes()).hexdigest(),
        "sources": [
            {
                "record_key": entry.record_key,
                "source_url": entry.source_url,
                "retrieved_at": entry.retrieved_at,
                "http_status": entry.http_status,
                "raw_sha256": entry.sha256,
                "api_version": entry.api_version,
            }
            for entry in sorted(evidence_entries, key=lambda item: item.record_key)
        ],
    }
    return document


def generate_dependency_graph(
    package: str,
    raw_dir: Path,
    output: Path | None = None,
    run_id: str | None = None,
    resume: bool = False,
) -> GraphReportResult:
    purl = normalize_versioned_purl(package)
    if run_id is not None and resume:
        raise ConfigurationError("--run-id and --resume are mutually exclusive")
    if run_id is not None:
        store = open_graph_store(raw_dir, purl, run_id)
    else:
        store = RawStore.start(raw_dir, graph_fingerprint(purl), resume=resume)
        with HttpClient(timeout_seconds=45, retry_attempts=3) as client:
            collect_dependency_graph(client, store, purl)
    document = build_graph_document(purl, store)
    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "-", package_name(purl))
    destination = output or Path("data/reports") / f"{safe_name}-dependency-graph.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps(document, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return GraphReportResult(
        run_id=store.run_id,
        path=destination,
        nodes=document["metrics"]["node_count"],
        root_advisories=document["metrics"]["root_advisory_count"],
        dependency_advisories=document["metrics"]["dependency_advisory_count"],
        complete=document["status"] == "complete",
    )
