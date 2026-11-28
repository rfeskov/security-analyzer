from __future__ import annotations

from urllib.parse import quote

from pydantic import ValidationError

from observatory.collectors.http import HttpClient
from observatory.config import SampleProject
from observatory.errors import CollectionError
from observatory.normalization.packages import (
    normalize_purl,
    normalize_versioned_purl,
    package_name,
)
from observatory.schemas import DepsDevDependencyGraph, DepsDevVersionKey
from observatory.storage.raw import RawStore

GRAPH_PROJECT_ID = "dependency-graph"


def version_url(key: DepsDevVersionKey, suffix: str = "") -> str:
    return (
        f"https://api.deps.dev/v3/systems/{quote(key.system.lower(), safe='')}"
        f"/packages/{quote(key.name, safe='')}/versions/{quote(key.version, safe='')}{suffix}"
    )


def graph_source_id(purl: str) -> str:
    return normalize_versioned_purl(purl)


def graph_record_key(purl: str) -> str:
    return f"depsdev_graph:{GRAPH_PROJECT_ID}:{graph_source_id(purl)}"


def version_source_id(key: DepsDevVersionKey) -> str:
    return f"{key.system.lower()}:{key.name}@{key.version}"


def version_record_key(key: DepsDevVersionKey) -> str:
    return f"depsdev_graph_version:{GRAPH_PROJECT_ID}:{version_source_id(key)}"


def collect_release(
    client: HttpClient,
    store: RawStore,
    project: SampleProject,
    version: str,
) -> None:
    name = package_name(project.package_purl)
    source_id = f"{name}@{version}"
    key = f"depsdev_release:{project.project_id}:{source_id}"
    if store.has(key):
        return
    url = (
        "https://api.deps.dev/v3/systems/pypi/packages/"
        f"{quote(name, safe='')}/versions/{quote(version, safe='')}"
    )
    result = client.get(url, allowed_statuses=(200, 404))
    store.put(
        record_type="depsdev_release",
        project_id=project.project_id,
        source_id=source_id,
        source_url=result.url,
        content=result.content,
        http_status=result.status_code,
        etag=result.etag,
        api_version="3",
    )


def collect_dependency_graph(
    client: HttpClient,
    store: RawStore,
    package: str,
) -> DepsDevDependencyGraph:
    purl = normalize_versioned_purl(package)
    requested = DepsDevVersionKey(
        system="PYPI", name=package_name(purl), version=purl.rsplit("@", 1)[1]
    )
    if not store.has(graph_record_key(purl)):
        result = client.get(version_url(requested, ":dependencies"))
        store.put(
            record_type="depsdev_graph",
            project_id=GRAPH_PROJECT_ID,
            source_id=graph_source_id(purl),
            source_url=result.url,
            content=result.content,
            http_status=result.status_code,
            etag=result.etag,
            api_version="3",
            metadata={"requested_purl": purl},
        )
    entry = store.get(graph_record_key(purl))
    try:
        graph = DepsDevDependencyGraph.model_validate_json(store.read(entry))
    except ValidationError as exc:
        raise CollectionError(f"Invalid deps.dev dependency graph for {purl}: {exc}") from exc
    if not graph.nodes or graph.nodes[0].relation != "SELF":
        raise CollectionError("deps.dev dependency graph has no valid root node")
    root = graph.nodes[0].versionKey
    if root.system.lower() != "pypi":
        raise CollectionError("Dependency graph root is not a PyPI package")
    actual_root = normalize_purl(f"pkg:pypi/{root.name}", root.version)
    if actual_root != purl:
        raise CollectionError(f"deps.dev resolved a different root: {actual_root}")
    for node in graph.nodes:
        key = node.versionKey
        if key.system.lower() != "pypi":
            raise CollectionError("Mixed-ecosystem graphs are not supported by this command")
        record_key = version_record_key(key)
        if store.has(record_key):
            continue
        result = client.get(version_url(key), allowed_statuses=(200, 404))
        store.put(
            record_type="depsdev_graph_version",
            project_id=GRAPH_PROJECT_ID,
            source_id=version_source_id(key),
            source_url=result.url,
            content=result.content,
            http_status=result.status_code,
            etag=result.etag,
            api_version="3",
        )
    return graph
