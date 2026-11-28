from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import timedelta

from pydantic import TypeAdapter

from observatory.collectors.http import HttpClient
from observatory.config import LoadedConfig, SampleProject
from observatory.normalization.packages import package_name
from observatory.schemas import GitHubAdvisory
from observatory.storage.raw import RawEntry, RawStore

_API_URL = "https://api.github.com/advisories"
_advisory_list = TypeAdapter(list[GitHubAdvisory])


def affects_query(name: str) -> str:
    variants = {name, name.replace("-", "_"), name.replace("-", ".")}
    return ",".join(sorted(variants))


@dataclass(frozen=True)
class CollectedGHSA:
    advisory: GitHubAdvisory
    raw_entry: RawEntry


def collect_ghsa(
    client: HttpClient,
    store: RawStore,
    config: LoadedConfig,
    project: SampleProject,
) -> list[CollectedGHSA]:
    selected_ids = config.data.selectors.ghsa_ids
    if selected_ids:
        return [_collect_one(client, store, project, ghsa_id) for ghsa_id in selected_ids]
    return _collect_package(client, store, config, project)


def _collect_one(
    client: HttpClient,
    store: RawStore,
    project: SampleProject,
    ghsa_id: str,
) -> CollectedGHSA:
    key = f"ghsa_advisory:{project.project_id}:{ghsa_id}"
    url = f"{_API_URL}/{ghsa_id}"
    if store.has(key):
        entry = store.get(key)
    else:
        result = client.get(url)
        entry = store.put(
            record_type="ghsa_advisory",
            project_id=project.project_id,
            source_id=ghsa_id,
            source_url=result.url,
            content=result.content,
            http_status=result.status_code,
            etag=result.etag,
            api_version="2026-03-10",
        )
    advisory = GitHubAdvisory.model_validate_json(store.read(entry))
    return CollectedGHSA(advisory, entry)


def _collect_package(
    client: HttpClient,
    store: RawStore,
    config: LoadedConfig,
    project: SampleProject,
) -> list[CollectedGHSA]:
    observation = config.data.observation
    affects = affects_query(package_name(project.package_purl))
    last_date = (observation.end_exclusive - timedelta(days=1)).date().isoformat()
    params: dict[str, str | int] | None = {
        "ecosystem": "pip",
        "affects": affects,
        "type": "reviewed",
        "published": f"{observation.start.date().isoformat()}..{last_date}",
        "per_page": 100,
        "sort": "published",
        "direction": "asc",
    }
    url: str | None = _API_URL
    page = 1
    collected: list[CollectedGHSA] = []
    while url:
        source_id = (
            f"{package_name(project.package_purl)}:"
            f"{hashlib.sha256(affects.encode()).hexdigest()[:12]}:page:{page}"
        )
        key = f"ghsa_page:{project.project_id}:{source_id}"
        if store.has(key):
            entry = store.get(key)
            result_data = _advisory_list.validate_json(store.read(entry))
            next_url = entry.metadata.get("next_url")
        else:
            result = client.get(url, params=params)
            result_data = _advisory_list.validate_python(result.data)
            next_url = result.links.get("next", {}).get("url")
            entry = store.put(
                record_type="ghsa_page",
                project_id=project.project_id,
                source_id=source_id,
                source_url=result.url,
                content=result.content,
                http_status=result.status_code,
                etag=result.etag,
                api_version="2026-03-10",
                metadata={"next_url": next_url},
            )
        collected.extend(CollectedGHSA(advisory, entry) for advisory in result_data)
        url = next_url
        params = None
        page += 1
    return collected
