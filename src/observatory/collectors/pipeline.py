from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import timedelta

from observatory.collectors.depsdev import collect_release
from observatory.collectors.ghsa import CollectedGHSA, collect_ghsa
from observatory.collectors.git_history import collect_git_history
from observatory.collectors.http import HttpClient
from observatory.collectors.osv import collect_osv
from observatory.config import LoadedConfig
from observatory.normalization.advisories import fixed_versions
from observatory.normalization.packages import normalize_purl
from observatory.normalization.repositories import requires_repository_adjudication
from observatory.storage.raw import RawStore


@dataclass(frozen=True)
class CollectionSummary:
    run_id: str
    advisories: int
    releases: int
    repository_exclusions: int = 0


def collect_study(config: LoadedConfig, resume: bool = False) -> CollectionSummary:
    store = RawStore.start(config.raw_dir, config.fingerprint, resume=resume)
    settings = config.data.collection
    advisory_count = 0
    release_count = 0
    repository_exclusions = 0
    with HttpClient(
        timeout_seconds=settings.timeout_seconds,
        retry_attempts=settings.retry_attempts,
        github_token=os.environ.get("GITHUB_TOKEN"),
        max_rate_limit_wait_seconds=settings.max_rate_limit_wait_seconds,
    ) as client:
        for project in config.sample:
            normalized_project = project.model_copy(
                update={"package_purl": normalize_purl(project.package_purl)}
            )
            collected: list[CollectedGHSA] = []
            if "ghsa" in settings.sources:
                collected = collect_ghsa(client, store, config, normalized_project)
            advisory_count += len(collected)
            osv_records = {}
            if "osv" in settings.sources:
                for item in collected:
                    osv_result = collect_osv(
                        client, store, normalized_project, item.advisory.ghsa_id
                    )
                    osv_records[item.advisory.ghsa_id] = osv_result.record
            if "depsdev" in settings.sources:
                versions = {
                    version
                    for item in collected
                    for version in fixed_versions(
                        item.advisory,
                        osv_records.get(item.advisory.ghsa_id),
                        normalized_project.package_purl,
                    )
                }
                for version in sorted(versions):
                    collect_release(client, store, normalized_project, version)
                    release_count += 1
            if "git" in settings.sources and requires_repository_adjudication(
                normalized_project.mapping_status
            ):
                repository_exclusions += 1
                continue
            if "git" in settings.sources:
                publications = [
                    value
                    for item in collected
                    for value in (item.advisory.published_at, item.advisory.nvd_published_at)
                    if value is not None
                ]
                earliest = min(publications) if publications else config.data.observation.start
                max_window = max(
                    [config.data.maintenance.primary_window_days]
                    + config.data.maintenance.sensitivity_windows_days
                )
                collect_git_history(
                    store,
                    normalized_project,
                    config.git_dir,
                    earliest - timedelta(days=max_window),
                    config.data.observation.end_exclusive,
                )
    return CollectionSummary(
        store.run_id,
        advisory_count,
        release_count,
        repository_exclusions,
    )
