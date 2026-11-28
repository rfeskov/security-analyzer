from __future__ import annotations

import csv
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from observatory.config import LoadedConfig, load_config
from observatory.schemas import CommitRecord
from observatory.storage.raw import RawStore


def write_study_config(
    tmp_path: Path,
    repository_url: str,
    ghsa_ids: list[str] | None = None,
    identity_map: dict[str, str] | None = None,
) -> Path:
    configs = tmp_path / "configs"
    configs.mkdir()
    data = {
        "schema_version": 1,
        "status": "test",
        "project": {
            "name": "test-observatory",
            "ecosystem": "PyPI",
            "repository_platform": "github",
        },
        "observation": {
            "start": "2024-01-01T00:00:00Z",
            "end_exclusive": "2024-12-31T00:00:00Z",
        },
        "sample": {
            "path": "configs/sample.csv",
            "mode": "synthetic_test",
            "require_reviewed_advisory": True,
            "selection_protocol": "docs/research-protocol.md",
        },
        "selectors": {"ghsa_ids": ghsa_ids or []},
        "storage": {
            "raw_dir": "data/raw",
            "git_dir": "data/git",
            "database": "data/observatory.sqlite",
            "processed_dir": "data/processed",
            "reports_dir": "data/reports",
            "validation_dir": "data/validation",
        },
        "collection": {
            "sources": ["git", "ghsa", "osv", "depsdev"],
            "max_concurrency": 1,
            "timeout_seconds": 2,
            "retry_attempts": 2,
            "resume": False,
            "execute_repository_code": False,
        },
        "maintenance": {
            "primary_window_days": 365,
            "sensitivity_windows_days": [180, 365],
            "exclude_bots": True,
            "bot_logins": ["dependabot[bot]"],
            "merge_commits_primary": "include",
            "merge_commits_sensitivity": ["include", "exclude"],
            "identity_map": identity_map,
        },
        "remediation": {
            "publication_primary": "ghsa_published_at",
            "publication_sensitivity": ["ghsa_published_at", "nvd_published_at"],
            "release_timestamp": "registry_published_at",
            "fixed_release_aggregation": "earliest_verified",
            "right_censor_at_observation_end": True,
        },
        "security_practices": {
            "enabled": False,
            "use_aggregate_score_as_ground_truth": False,
        },
        "dependencies": {
            "enabled": False,
            "graph_types": ["declared", "resolved", "locked"],
        },
        "analysis": {
            "primary_outcome": "patch_available_at_publication",
            "secondary_outcome": "post_publication_fix_delay",
            "cluster_by": "project_id",
            "random_seed": 42,
            "run_robustness_checks": True,
        },
        "validation": {
            "manual_labels": "data/validation/manual_labels.csv",
            "quality_report": "data/reports/validation.json",
        },
    }
    config_path = configs / "study.yaml"
    config_path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    with (configs / "sample.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "project_id",
                "package_purl",
                "repository_url",
                "role",
                "mapping_method",
                "mapping_status",
                "notes",
            ],
        )
        writer.writeheader()
        writer.writerow(
            {
                "project_id": "demo",
                "package_purl": "pkg:pypi/Demo",
                "repository_url": repository_url,
                "role": "synthetic_test",
                "mapping_method": "test_fixture",
                "mapping_status": "needs_validation",
                "notes": "synthetic",
            }
        )
    return config_path


def advisory(ghsa_id: str, cve_id: str, fixed_version: str | None) -> dict[str, Any]:
    return {
        "ghsa_id": ghsa_id,
        "cve_id": cve_id,
        "url": f"https://api.github.com/advisories/{ghsa_id}",
        "html_url": f"https://github.com/advisories/{ghsa_id}",
        "summary": f"Synthetic advisory {ghsa_id}",
        "type": "reviewed",
        "severity": "high",
        "source_code_location": "https://example.invalid/demo",
        "identifiers": [
            {"type": "GHSA", "value": ghsa_id},
            {"type": "CVE", "value": cve_id},
        ],
        "references": [],
        "published_at": "2024-06-01T12:00:00Z",
        "nvd_published_at": "2024-06-01T13:00:00Z",
        "withdrawn_at": None,
        "vulnerabilities": [
            {
                "package": {"ecosystem": "pip", "name": "demo"},
                "vulnerable_version_range": f"< {fixed_version}" if fixed_version else ">= 0",
                "first_patched_version": fixed_version,
                "vulnerable_functions": [],
            }
        ],
        "cvss": None,
        "cvss_severities": None,
    }


def osv(ghsa_id: str, cve_id: str, fixed_version: str | None) -> dict[str, Any]:
    events: list[dict[str, str]] = [{"introduced": "0"}]
    if fixed_version:
        events.append({"fixed": fixed_version})
    return {
        "id": ghsa_id,
        "aliases": [cve_id, f"PYSEC-{cve_id}"],
        "summary": f"Synthetic advisory {ghsa_id}",
        "modified": "2024-06-02T00:00:00Z",
        "published": "2024-06-01T12:00:00Z",
        "references": [],
        "affected": [
            {
                "package": {"name": "demo", "ecosystem": "PyPI", "purl": "pkg:pypi/demo"},
                "ranges": [{"type": "ECOSYSTEM", "events": events}],
                "versions": [],
            }
        ],
        "severity": [],
    }


def release(version: str, published_at: str) -> dict[str, Any]:
    return {
        "versionKey": {"system": "PYPI", "name": "demo", "version": version},
        "publishedAt": published_at,
        "advisoryKeys": [],
        "links": [],
        "relatedProjects": [
            {
                "projectKey": {"id": "example.invalid/demo"},
                "relationProvenance": "UNVERIFIED_METADATA",
                "relationType": "SOURCE_REPO",
            }
        ],
    }


def commit(
    suffix: str,
    date: str,
    name: str,
    email: str,
    parents: list[str] | None = None,
) -> CommitRecord:
    return CommitRecord(
        sha=suffix * 40,
        author_name=name,
        author_email=email,
        author_date=date,
        committer_date=date,
        parents=parents or [],
    )


def seed_snapshot(config: LoadedConfig) -> None:
    store = RawStore.start(config.raw_dir, config.fingerprint)
    timestamp = datetime(2024, 12, 31, tzinfo=UTC)
    advisories = [
        ("GHSA-PRE-0001", "CVE-2024-0001", "1.0.1"),
        ("GHSA-POST-0002", "CVE-2024-0002", "1.0.2"),
        ("GHSA-UNFIX-0003", "CVE-2024-0003", None),
        ("GHSA-TIME-0004", "CVE-2024-0004", "1.0.3"),
        ("GHSA-ALIAS-0005", "CVE-2024-0001", "1.0.1"),
    ]
    for ghsa_id, cve_id, fixed_version in advisories:
        store.put_json(
            record_type="ghsa_advisory",
            project_id="demo",
            source_id=ghsa_id,
            source_url=f"https://api.github.com/advisories/{ghsa_id}",
            value=advisory(ghsa_id, cve_id, fixed_version),
            http_status=200,
            retrieved_at=timestamp,
        )
        store.put_json(
            record_type="osv_advisory",
            project_id="demo",
            source_id=ghsa_id,
            source_url=f"https://api.osv.dev/v1/vulns/{ghsa_id}",
            value=osv(ghsa_id, cve_id, fixed_version),
            http_status=200,
            retrieved_at=timestamp,
        )
    for version, published_at in [
        ("1.0.1", "2024-06-01T10:00:00Z"),
        ("1.0.2", "2024-06-03T12:00:00Z"),
    ]:
        store.put_json(
            record_type="depsdev_release",
            project_id="demo",
            source_id=f"demo@{version}",
            source_url=f"https://api.deps.dev/v3/systems/pypi/packages/demo/versions/{version}",
            value=release(version, published_at),
            http_status=200,
            retrieved_at=timestamp,
        )
    commits = [
        commit("a", "2024-01-01T10:00:00Z", "Alice", "alice@example.com"),
        commit("b", "2024-02-01T10:00:00Z", "Alice Old", "alice-old@example.com", ["a" * 40]),
        commit("c", "2024-03-01T10:00:00Z", "Bob", "bob@example.com", ["b" * 40]),
        commit("d", "2024-04-01T10:00:00Z", "Carol", "carol@example.com", ["c" * 40]),
        commit(
            "e",
            "2024-04-02T10:00:00Z",
            "dependabot[bot]",
            "dependabot[bot]@users.noreply.github.com",
            ["d" * 40],
        ),
        commit(
            "f",
            "2024-04-03T10:00:00Z",
            "dependabot[bot]",
            "dependabot[bot]@users.noreply.github.com",
            ["e" * 40],
        ),
    ]
    store.put_json(
        record_type="git_history",
        project_id="demo",
        source_id="commits",
        source_url="https://example.invalid/demo",
        value={
            "repository_url": "https://example.invalid/demo",
            "head_commit": "f" * 40,
            "commits": [value.model_dump(mode="json") for value in commits],
        },
        http_status=None,
        retrieved_at=timestamp,
    )


def loaded_seeded_config(tmp_path: Path) -> tuple[LoadedConfig, Path]:
    identity_map = {
        "alice@example.com": "person:alice",
        "alice-old@example.com": "person:alice",
    }
    path = write_study_config(tmp_path, "https://example.invalid/demo", identity_map=identity_map)
    config = load_config(path)
    seed_snapshot(config)
    return config, path
