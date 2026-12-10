from __future__ import annotations

import hashlib
import json
import os
import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd
from pydantic import TypeAdapter
from sqlalchemy import inspect
from sqlalchemy.orm import Session

from observatory import __version__
from observatory.config import LoadedConfig, SampleProject, window_start
from observatory.errors import SnapshotError
from observatory.ids import canonical_json, stable_id, utc
from observatory.metrics.maintenance import (
    calculate_maintenance_metrics,
    is_bot,
    normalize_identity,
)
from observatory.metrics.remediation import ReleaseCandidate, calculate_remediation
from observatory.normalization.advisories import aliases_for, canonical_vulnerability_id
from observatory.normalization.packages import normalize_purl, purl_from_ecosystem
from observatory.normalization.repositories import requires_repository_adjudication
from observatory.schemas import (
    CommitRecord,
    DepsDevVersion,
    GitHistory,
    GitHubAdvisory,
    OSVRecord,
)
from observatory.storage.database import migrate, session_scope
from observatory.storage.models import (
    AffectedRange,
    Commit,
    ContributorIdentity,
    DatasetInfo,
    Evidence,
    Exclusion,
    FixObservation,
    Project,
    ProjectWindow,
    Release,
    Vulnerability,
)
from observatory.storage.raw import RawEntry, latest_snapshot

_advisory_list = TypeAdapter(list[GitHubAdvisory])


@dataclass(frozen=True)
class AdvisoryInput:
    project: SampleProject
    advisory: GitHubAdvisory
    entry: RawEntry
    osv: OSVRecord | None
    osv_entry: RawEntry | None


@dataclass(frozen=True)
class BuildResult:
    run_id: str
    projects: int
    vulnerabilities: int
    observations: int
    windows: int
    manifest_path: Path


def build_study(config: LoadedConfig) -> BuildResult:
    run_id, entries = latest_snapshot(config.raw_dir, verify=True)
    fingerprints = {entry.config_fingerprint for entry in entries}
    if fingerprints != {config.fingerprint}:
        raise SnapshotError("Snapshot was collected with a different config or sample")
    projects = {
        project.project_id: project.model_copy(
            update={"package_purl": normalize_purl(project.package_purl)}
        )
        for project in config.sample
    }
    advisory_inputs, osv_entries = _load_advisories(entries, projects, config.raw_dir)
    releases, missing_release_entries = _load_releases(entries, config.raw_dir)
    git_histories, git_entries = _load_git(entries, config.raw_dir)
    blocked_projects = {
        project_id
        for project_id, project in projects.items()
        if requires_repository_adjudication(project.mapping_status)
    }
    git_histories = {
        project_id: history
        for project_id, history in git_histories.items()
        if project_id not in blocked_projects
    }
    git_entries = {
        project_id: entry
        for project_id, entry in git_entries.items()
        if project_id not in blocked_projects
    }

    config.database.parent.mkdir(parents=True, exist_ok=True)
    temporary_database = config.database.parent / f".{config.database.name}.{uuid.uuid4().hex}.tmp"
    try:
        migrate(temporary_database)
        with session_scope(temporary_database) as session:
            for key, value in {
                "dataset_version": "0.1.0",
                "collection_run_id": run_id,
                "config_fingerprint": config.fingerprint,
                "extractor_version": __version__,
                "database_schema_version": "1",
            }.items():
                session.add(DatasetInfo(key=key, value=value))
            for project in projects.values():
                session.add(
                    Project(
                        id=project.project_id,
                        package_purl=project.package_purl,
                        repository_url=project.repository_url,
                        ecosystem=config.data.project.ecosystem,
                        role=project.role,
                        mapping_method=project.mapping_method,
                        mapping_status=project.mapping_status,
                        notes=project.notes,
                    )
                )
            _insert_missing_release_exclusions(session, missing_release_entries)
            vulnerabilities = _insert_vulnerabilities(session, advisory_inputs)
            ranges = _insert_affected_ranges(session, advisory_inputs, vulnerabilities)
            release_models = _insert_release_models(session, releases)
            identities, commits = _insert_commit_models(session, config, git_histories, git_entries)
            observations, windows = _insert_observations(
                session,
                config,
                advisory_inputs,
                vulnerabilities,
                ranges,
                release_models,
                releases,
                identities,
                commits,
                git_entries,
                osv_entries,
            )
            session.flush()
            processed = _write_processed_tables(session, config.processed_dir)
            manifest_path = _write_dataset_manifest(
                config,
                run_id,
                entries,
                processed,
                observations,
                windows,
            )
        os.replace(temporary_database, config.database)
    except BaseException:
        temporary_database.unlink(missing_ok=True)
        raise
    return BuildResult(
        run_id,
        len(projects),
        len(vulnerabilities),
        observations,
        windows,
        manifest_path,
    )


def _load_advisories(
    entries: list[RawEntry],
    projects: dict[str, SampleProject],
    raw_root: Path,
) -> tuple[list[AdvisoryInput], dict[tuple[str, str], RawEntry]]:
    osv_records: dict[tuple[str, str], OSVRecord] = {}
    osv_entries: dict[tuple[str, str], RawEntry] = {}
    for entry in entries:
        if entry.record_type != "osv_advisory":
            continue
        osv_entries[(entry.project_id, entry.source_id)] = entry
        if entry.http_status == 200:
            osv_records[(entry.project_id, entry.source_id)] = OSVRecord.model_validate_json(
                (raw_root / entry.storage_path).read_bytes()
            )
    inputs: list[AdvisoryInput] = []
    seen: set[tuple[str, str]] = set()
    for entry in entries:
        if entry.record_type not in {"ghsa_advisory", "ghsa_page"}:
            continue
        content = (raw_root / entry.storage_path).read_bytes()
        advisories = (
            [GitHubAdvisory.model_validate_json(content)]
            if entry.record_type == "ghsa_advisory"
            else _advisory_list.validate_json(content)
        )
        for advisory in advisories:
            key = (entry.project_id, advisory.ghsa_id)
            if key in seen:
                continue
            seen.add(key)
            inputs.append(
                AdvisoryInput(
                    projects[entry.project_id],
                    advisory,
                    entry,
                    osv_records.get(key),
                    osv_entries.get(key),
                )
            )
    return inputs, osv_entries


def _load_releases(
    entries: list[RawEntry],
    raw_root: Path,
) -> tuple[dict[tuple[str, str], tuple[DepsDevVersion, RawEntry]], list[RawEntry]]:
    releases: dict[tuple[str, str], tuple[DepsDevVersion, RawEntry]] = {}
    missing: list[RawEntry] = []
    for entry in entries:
        if entry.record_type != "depsdev_release":
            continue
        if entry.http_status == 404:
            missing.append(entry)
            continue
        if entry.http_status != 200:
            continue
        name, version = entry.source_id.rsplit("@", 1)
        content = (raw_root / entry.storage_path).read_bytes()
        releases[(name, version)] = (DepsDevVersion.model_validate_json(content), entry)
    return releases, missing


def _load_git(
    entries: list[RawEntry], raw_root: Path
) -> tuple[dict[str, GitHistory], dict[str, RawEntry]]:
    histories: dict[str, GitHistory] = {}
    raw_entries: dict[str, RawEntry] = {}
    for entry in entries:
        if entry.record_type != "git_history":
            continue
        histories[entry.project_id] = GitHistory.model_validate_json(
            (raw_root / entry.storage_path).read_bytes()
        )
        raw_entries[entry.project_id] = entry
    return histories, raw_entries


def _insert_vulnerabilities(
    session: Session,
    inputs: list[AdvisoryInput],
) -> dict[str, Vulnerability]:
    grouped: dict[str, list[AdvisoryInput]] = defaultdict(list)
    for item in inputs:
        grouped[canonical_vulnerability_id(item.advisory, item.osv)].append(item)
    models: dict[str, Vulnerability] = {}
    for vulnerability_id, items in sorted(grouped.items()):
        aliases: set[str] = set()
        source_urls: set[str] = set()
        raw_hashes: set[str] = set()
        ghsa_dates = []
        nvd_dates = []
        withdrawn_dates = []
        severity: dict[str, Any] = {"ghsa": [], "osv": []}
        for item in items:
            aliases.update(aliases_for(item.advisory, item.osv))
            source_urls.add(item.advisory.html_url)
            raw_hashes.add(item.entry.sha256)
            if item.advisory.published_at:
                ghsa_dates.append(utc(item.advisory.published_at))
            if item.advisory.nvd_published_at:
                nvd_dates.append(utc(item.advisory.nvd_published_at))
            if item.advisory.withdrawn_at:
                withdrawn_dates.append(utc(item.advisory.withdrawn_at))
            severity["ghsa"].append(
                {
                    "severity": item.advisory.severity,
                    "cvss": item.advisory.cvss,
                    "cvss_severities": item.advisory.cvss_severities,
                    "source": item.advisory.ghsa_id,
                }
            )
            if item.osv:
                source_urls.add(item.osv_entry.source_url if item.osv_entry else "")
                raw_hashes.add(item.osv_entry.sha256 if item.osv_entry else "")
                severity["osv"].append({"severity": item.osv.severity, "source": item.osv.id})
        model = Vulnerability(
            id=vulnerability_id,
            canonical_source_id=items[0].advisory.ghsa_id,
            aliases=sorted(aliases),
            ghsa_published_at=min(ghsa_dates) if ghsa_dates else None,
            nvd_published_at=min(nvd_dates) if nvd_dates else None,
            severity=severity,
            withdrawn_at=min(withdrawn_dates) if withdrawn_dates else None,
            source_urls=sorted(url for url in source_urls if url),
            raw_sha256=sorted(raw_hashes),
        )
        session.add(model)
        models[vulnerability_id] = model
    session.flush()
    return models


def _insert_affected_ranges(
    session: Session,
    inputs: list[AdvisoryInput],
    vulnerabilities: dict[str, Vulnerability],
) -> dict[str, list[AffectedRange]]:
    ranges: dict[str, list[AffectedRange]] = defaultdict(list)
    seen: set[str] = set()
    for item in inputs:
        vulnerability_id = canonical_vulnerability_id(item.advisory, item.osv)
        for ghsa_affected in item.advisory.vulnerabilities:
            if ghsa_affected.package.ecosystem.lower() not in {"pypi", "pip"}:
                continue
            purl = purl_from_ecosystem(ghsa_affected.package.ecosystem, ghsa_affected.package.name)
            values = (
                vulnerability_id,
                purl,
                "GHSA",
                "GHSA",
                "",
                ghsa_affected.first_patched_version or "",
                ghsa_affected.vulnerable_version_range or "",
            )
            range_id = stable_id("range", *values)
            if range_id in seen:
                continue
            seen.add(range_id)
            model = AffectedRange(
                id=range_id,
                vulnerability_id=vulnerability_id,
                package_purl=purl,
                range_type="GHSA",
                introduced=None,
                fixed_version=ghsa_affected.first_patched_version,
                vulnerable_version_range=ghsa_affected.vulnerable_version_range,
                source_name="GHSA",
                source_url=item.advisory.html_url,
                raw_sha256=item.entry.sha256,
            )
            ranges[vulnerability_id].append(model)
            session.add(model)
        if not item.osv or not item.osv_entry:
            continue
        for osv_affected in item.osv.affected:
            if osv_affected.package.ecosystem.lower() not in {"pypi", "pip"}:
                continue
            purl = purl_from_ecosystem(osv_affected.package.ecosystem, osv_affected.package.name)
            for version_range in osv_affected.ranges:
                introduced_values = [event.introduced for event in version_range.events]
                fixed_values = [event.fixed for event in version_range.events]
                introduced = next((value for value in introduced_values if value), None)
                fixed_versions: list[str | None] = [value for value in fixed_values if value]
                for fixed_version in fixed_versions or [None]:
                    values = (
                        vulnerability_id,
                        purl,
                        "OSV",
                        version_range.type,
                        introduced or "",
                        fixed_version or "",
                        "",
                    )
                    range_id = stable_id("range", *values)
                    if range_id in seen:
                        continue
                    seen.add(range_id)
                    model = AffectedRange(
                        id=range_id,
                        vulnerability_id=vulnerability_id,
                        package_purl=purl,
                        range_type=version_range.type,
                        introduced=introduced,
                        fixed_version=fixed_version,
                        vulnerable_version_range=None,
                        source_name="OSV",
                        source_url=item.osv_entry.source_url,
                        raw_sha256=item.osv_entry.sha256,
                    )
                    ranges[vulnerability_id].append(model)
                    session.add(model)
    session.flush()
    return ranges


def _insert_missing_release_exclusions(session: Session, entries: list[RawEntry]) -> None:
    for entry in entries:
        session.add(
            Exclusion(
                id=stable_id("exclusion", "release_not_found", entry.record_key),
                entity_type="release",
                entity_id=entry.source_id,
                reason_code="release_not_found",
                reason_detail="deps.dev returned 404 for a fixed version",
                excluded_at_stage="release_normalization",
                source_raw_sha256=entry.sha256,
            )
        )


def _insert_release_models(
    session: Session,
    releases: dict[tuple[str, str], tuple[DepsDevVersion, RawEntry]],
) -> dict[str, Release]:
    models: dict[str, Release] = {}
    for (_, _version), (record, entry) in sorted(releases.items()):
        purl = normalize_purl(f"pkg:pypi/{record.versionKey.name}")
        release_id = stable_id("release", purl, record.versionKey.version)
        if release_id in models:
            continue
        related = next(
            (
                project
                for project in record.relatedProjects
                if project.relationType == "SOURCE_REPO"
            ),
            None,
        )
        repository = related.projectKey.get("id") if related else None
        if repository and not repository.startswith(("http://", "https://")):
            repository = "https://" + repository
        model = Release(
            id=release_id,
            package_purl=purl,
            version=record.versionKey.version,
            registry_published_at=utc(record.publishedAt) if record.publishedAt else None,
            source_repository_url=repository,
            repository_relation_provenance=related.relationProvenance if related else None,
            source_url=entry.source_url,
            raw_sha256=entry.sha256,
        )
        models[release_id] = model
        session.add(model)
    session.flush()
    return models


def _insert_commit_models(
    session: Session,
    config: LoadedConfig,
    histories: dict[str, GitHistory],
    raw_entries: dict[str, RawEntry],
) -> tuple[dict[str, ContributorIdentity], dict[str, list[CommitRecord]]]:
    identities: dict[str, ContributorIdentity] = {}
    commits_by_project: dict[str, list[CommitRecord]] = {}
    for project_id, history in histories.items():
        commits_by_project[project_id] = history.commits
        for commit in history.commits:
            key, method = normalize_identity(commit, config.data.maintenance.identity_map)
            identity_id = stable_id("identity", project_id, key)
            identity = identities.get(identity_id)
            bot = is_bot(commit, config.data.maintenance.bot_logins)
            alias = {"name": commit.author_name, "email": commit.author_email}
            if identity is None:
                identity = ContributorIdentity(
                    id=identity_id,
                    project_id=project_id,
                    normalized_key=key,
                    aliases=[alias],
                    identity_method=method,
                    is_bot=bot,
                )
                identities[identity_id] = identity
                session.add(identity)
            elif alias not in identity.aliases:
                identity.aliases = [*identity.aliases, alias]
    session.flush()
    for project_id, history in histories.items():
        raw_entry = raw_entries[project_id]
        for commit in history.commits:
            key, _ = normalize_identity(commit, config.data.maintenance.identity_map)
            identity_id = stable_id("identity", project_id, key)
            session.add(
                Commit(
                    id=stable_id("commit", project_id, commit.sha),
                    project_id=project_id,
                    sha=commit.sha,
                    identity_id=identity_id,
                    author_date=utc(commit.author_date),
                    committer_date=utc(commit.committer_date),
                    parent_count=len(commit.parents),
                    is_merge=commit.is_merge,
                    is_bot=is_bot(commit, config.data.maintenance.bot_logins),
                    raw_sha256=raw_entry.sha256,
                )
            )
    session.flush()
    return identities, commits_by_project


def _insert_observations(
    session: Session,
    config: LoadedConfig,
    inputs: list[AdvisoryInput],
    vulnerabilities: dict[str, Vulnerability],
    ranges: dict[str, list[AffectedRange]],
    release_models: dict[str, Release],
    releases: dict[tuple[str, str], tuple[DepsDevVersion, RawEntry]],
    identities: dict[str, ContributorIdentity],
    commits: dict[str, list[CommitRecord]],
    git_entries: dict[str, RawEntry],
    osv_entries: dict[tuple[str, str], RawEntry],
) -> tuple[int, int]:
    grouped: dict[tuple[str, str], list[AdvisoryInput]] = defaultdict(list)
    for item in inputs:
        vulnerability_id = canonical_vulnerability_id(item.advisory, item.osv)
        grouped[(item.project.project_id, vulnerability_id)].append(item)
    observations = 0
    windows = 0
    for (project_id, vulnerability_id), items in sorted(grouped.items()):
        project = items[0].project
        vulnerability = vulnerabilities[vulnerability_id]
        if vulnerability.withdrawn_at:
            _add_exclusion(
                session,
                "vulnerability",
                f"{project_id}:{vulnerability_id}",
                "advisory_withdrawn",
                "Withdrawn advisory excluded from remediation observations",
                items[0].entry.sha256,
            )
            continue
        project_ranges = [
            value
            for value in ranges[vulnerability_id]
            if value.package_purl == project.package_purl
        ]
        if not project_ranges:
            _add_exclusion(
                session,
                "vulnerability",
                f"{project_id}:{vulnerability_id}",
                "package_not_in_affected_ranges",
                "No affected range matches the sample package",
                items[0].entry.sha256,
            )
            continue
        fixed_versions = sorted(
            {value.fixed_version for value in project_ranges if value.fixed_version}
        )
        candidates: list[ReleaseCandidate] = []
        release_evidence: list[RawEntry] = []
        for version in fixed_versions:
            release_id = stable_id("release", project.package_purl, version)
            model = release_models.get(release_id)
            if model:
                candidates.append(ReleaseCandidate(release_id, model.registry_published_at))
                release_record = releases.get((project.package_purl.split("/")[-1], version))
                if release_record:
                    release_evidence.append(release_record[1])
            else:
                candidates.append(ReleaseCandidate(release_id, None))
        publication_source = config.data.remediation.publication_primary
        publication_at = getattr(vulnerability, publication_source)
        result = calculate_remediation(
            publication_at,
            candidates,
            config.data.observation.end_exclusive,
        )
        observation_id = stable_id("observation", project_id, vulnerability_id, publication_source)
        observation = FixObservation(
            id=observation_id,
            project_id=project_id,
            vulnerability_id=vulnerability_id,
            publication_at=publication_at,
            publication_source=publication_source,
            observation_end=config.data.observation.end_exclusive,
            fixed_release_id=result.fixed_release_id,
            fixed_release_at=result.fixed_release_at,
            signed_release_delta_seconds=result.signed_delta_seconds,
            classification=result.classification,
            patch_available_at_publication=result.patch_available_at_publication,
            event_observed=result.event_observed,
            censored=result.censored,
            censoring_date=result.censoring_date,
            mapping_method="GHSA first_patched_version + OSV fixed ranges + deps.dev publishedAt",
            mapping_validated=None,
        )
        session.add(observation)
        observations += 1
        for item in items:
            _add_evidence(
                session,
                "fix_observation",
                observation_id,
                item.entry,
                observation.mapping_method,
            )
            osv_entry = osv_entries.get((project_id, item.advisory.ghsa_id))
            if osv_entry:
                _add_evidence(
                    session,
                    "fix_observation",
                    observation_id,
                    osv_entry,
                    observation.mapping_method,
                )
        for entry in release_evidence:
            _add_evidence(
                session,
                "fix_observation",
                observation_id,
                entry,
                observation.mapping_method,
            )
        if publication_at is None:
            _add_exclusion(
                session,
                "fix_observation",
                observation_id,
                "publication_time_unknown",
                "Cannot construct an exposure window without the primary publication date",
                items[0].entry.sha256,
            )
            continue
        git_entry = git_entries.get(project_id)
        if not git_entry:
            adjudication_required = requires_repository_adjudication(project.mapping_status)
            _add_exclusion(
                session,
                "project_window",
                f"{project_id}:{vulnerability_id}",
                "ambiguous_repository_mapping"
                if adjudication_required
                else "git_history_unavailable",
                (
                    f"Repository mapping requires adjudication: {project.mapping_status}"
                    if adjudication_required
                    else "No Git history was collected for the project"
                ),
                items[0].entry.sha256,
            )
            continue
        start = window_start(config, publication_at)
        metrics = calculate_maintenance_metrics(
            commits.get(project_id, []),
            start,
            publication_at,
            merge_policy=config.data.maintenance.merge_commits_primary,
            exclude_bots=config.data.maintenance.exclude_bots,
            bot_logins=config.data.maintenance.bot_logins,
            identity_map=config.data.maintenance.identity_map,
        )
        window_definition = (
            f"rolling_{config.data.maintenance.primary_window_days}d_before_{publication_source}"
        )
        window_id = stable_id("window", project_id, vulnerability_id, window_definition)
        session.add(
            ProjectWindow(
                id=window_id,
                project_id=project_id,
                vulnerability_id=vulnerability_id,
                window_start=start,
                window_end=publication_at,
                window_definition=window_definition,
                commit_count=metrics.commit_count,
                active_contributors=metrics.active_contributors,
                hhi=metrics.hhi,
                top_1_share=metrics.top_1_share,
                top_5_share=metrics.top_5_share,
                contributors_to_50pct=metrics.contributors_to_50pct,
                merge_commit_policy=config.data.maintenance.merge_commits_primary,
                bot_policy_version=hashlib.sha256(
                    canonical_json(
                        {
                            "exclude": config.data.maintenance.exclude_bots,
                            "logins": sorted(config.data.maintenance.bot_logins),
                        }
                    ).encode()
                ).hexdigest(),
                identity_map_version=hashlib.sha256(
                    canonical_json(config.data.maintenance.identity_map).encode()
                ).hexdigest(),
                metric_version=__version__,
                raw_sha256=git_entry.sha256,
            )
        )
        _add_evidence(
            session,
            "project_window",
            window_id,
            git_entry,
            "Git author_date + configured identity/bot/merge policies",
        )
        windows += 1
    session.flush()
    return observations, windows


def _add_evidence(
    session: Session,
    entity_type: str,
    entity_id: str,
    entry: RawEntry,
    method: str,
) -> None:
    session.add(
        Evidence(
            id=stable_id("evidence", entity_type, entity_id, entry.sha256, method),
            entity_type=entity_type,
            entity_id=entity_id,
            source_url=entry.source_url,
            raw_object_sha256=entry.sha256,
            extractor_version=__version__,
            mapping_method=method,
        )
    )


def _add_exclusion(
    session: Session,
    entity_type: str,
    entity_id: str,
    reason_code: str,
    detail: str,
    raw_sha256: str,
) -> None:
    session.add(
        Exclusion(
            id=stable_id("exclusion", entity_type, entity_id, reason_code),
            entity_type=entity_type,
            entity_id=entity_id,
            reason_code=reason_code,
            reason_detail=detail,
            excluded_at_stage="observation_build",
            source_raw_sha256=raw_sha256,
        )
    )


def _write_processed_tables(session: Session, directory: Path) -> dict[str, Path]:
    directory.mkdir(parents=True, exist_ok=True)
    outputs = {
        "fix_observations": (FixObservation, directory / "fix_observations.parquet"),
        "project_windows": (ProjectWindow, directory / "project_windows.parquet"),
        "commits": (Commit, directory / "commits.parquet"),
    }
    paths: dict[str, Path] = {}
    for name, (model, path) in outputs.items():
        columns = [column.key for column in inspect(model).columns]
        rows = [_model_dict(row, columns) for row in session.query(model).all()]
        frame = (
            pd.DataFrame(rows, columns=columns).sort_values(by=columns[0]).reset_index(drop=True)
        )
        frame.to_parquet(path, index=False)
        paths[name] = path
    return paths


def _model_dict(model: object, columns: list[str]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for column in columns:
        value = getattr(model, column)
        if isinstance(value, datetime):
            value = utc(value)
        result[column] = value
    return result


def _write_dataset_manifest(
    config: LoadedConfig,
    run_id: str,
    entries: list[RawEntry],
    processed: dict[str, Path],
    observations: int,
    windows: int,
) -> Path:
    files = {}
    for name, path in sorted(processed.items()):
        content = path.read_bytes()
        frame = pd.read_parquet(path)
        files[name] = {
            "path": path.relative_to(config.root).as_posix(),
            "sha256": hashlib.sha256(content).hexdigest(),
            "rows": len(frame),
        }
    raw_manifest = config.raw_dir / "manifests" / f"{run_id}.jsonl"
    manifest = {
        "dataset_version": "0.1.0",
        "collection_run_id": run_id,
        "created_at": datetime.now(UTC).isoformat(),
        "source_code_version": __version__,
        "source_code_commit": os.environ.get("GITHUB_SHA"),
        "research_config_sha256": config.fingerprint,
        "raw_snapshot_manifest_sha256": hashlib.sha256(raw_manifest.read_bytes()).hexdigest(),
        "raw_object_count": len(entries),
        "database_schema_version": 1,
        "analysis_version": "0.1.0",
        "random_seed": config.data.analysis.random_seed,
        "observation_count": observations,
        "project_window_count": windows,
        "files": files,
    }
    path = config.processed_dir / "dataset-manifest.json"
    path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path
