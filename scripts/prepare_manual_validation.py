from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any
from urllib.parse import quote

from observatory.collectors.http import HttpClient
from observatory.config import LoadedConfig, load_config
from observatory.normalization.packages import package_name
from observatory.normalization.repositories import github_repository
from observatory.storage.database import session_scope
from observatory.storage.models import (
    AffectedRange,
    Evidence,
    FixObservation,
    Project,
    Release,
    Vulnerability,
)
from observatory.storage.raw import latest_snapshot

REVIEW_FIELDS = [
    "reviewer_id",
    "reviewer_type",
    "label",
    "error_type",
    "evidence_url",
    "notes",
    "validated_at",
]
LABELS = ["correct", "incorrect", "uncertain", "not_applicable"]


def write_review_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    existing: dict[str, dict[str, str]] = {}
    if path.exists():
        with path.open(newline="", encoding="utf-8") as handle:
            existing = {row["review_id"]: row for row in csv.DictReader(handle)}
    for row in rows:
        previous = existing.get(row["review_id"], {})
        for field in REVIEW_FIELDS:
            row[field] = previous.get(field, "")
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(rows[0]) if rows else ["review_id", *REVIEW_FIELDS]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def registry_repositories(metadata: dict[str, Any]) -> list[str]:
    info = metadata.get("info") or {}
    candidates = [info.get("home_page"), info.get("download_url")]
    for label, value in (info.get("project_urls") or {}).items():
        if label.casefold() not in {"sponsor", "sponsors", "donate", "donation", "funding"}:
            candidates.append(value)
    return sorted({repository for value in candidates if (repository := github_repository(value))})


def prepare_repository_rows(
    config: LoadedConfig,
    raw_dir: Path,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    rows = []
    manifest_entries = []
    raw_dir.mkdir(parents=True, exist_ok=True)
    with HttpClient(timeout_seconds=20, retry_attempts=3) as client:
        for project in config.sample:
            name = package_name(project.package_purl)
            url = f"https://pypi.org/pypi/{quote(name, safe='')}/json"
            result = client.get(url, allowed_statuses=(200, 404))
            digest = hashlib.sha256(result.content).hexdigest()
            path = raw_dir / f"{name}-{digest[:12]}.json"
            path.write_bytes(result.content)
            metadata = (
                result.data if result.status_code == 200 and isinstance(result.data, dict) else {}
            )
            registry = registry_repositories(metadata)
            if not registry:
                assessment = "unknown"
            elif project.repository_url in registry:
                assessment = "match"
            else:
                assessment = "registry_disagreement"
            rows.append(
                {
                    "review_id": f"repository:{project.project_id}",
                    "project_id": project.project_id,
                    "package_purl": project.package_purl,
                    "current_repository_url": project.repository_url,
                    "ghsa_source_repository_url": project.repository_url,
                    "registry_repository_urls": ";".join(registry),
                    "pypi_metadata_url": url,
                    "automatic_assessment": assessment,
                    "raw_object_sha256": digest,
                }
            )
            manifest_entries.append(
                {
                    "project_id": project.project_id,
                    "url": url,
                    "http_status": result.status_code,
                    "sha256": digest,
                    "path": path.name,
                }
            )
    return rows, {"schema_version": 1, "entries": manifest_entries}


def _observation_records(config: LoadedConfig) -> list[dict[str, Any]]:
    records = []
    with session_scope(config.database, read_only=True) as session:
        observations = session.query(FixObservation).order_by(FixObservation.id).all()
        for observation in observations:
            vulnerability = session.get(Vulnerability, observation.vulnerability_id)
            release = (
                session.get(Release, observation.fixed_release_id)
                if observation.fixed_release_id
                else None
            )
            ranges = (
                session.query(AffectedRange)
                .filter(
                    AffectedRange.vulnerability_id == observation.vulnerability_id,
                    AffectedRange.package_purl == _project_package(session, observation.project_id),
                )
                .all()
            )
            evidence = (
                session.query(Evidence)
                .filter(
                    Evidence.entity_type == "fix_observation",
                    Evidence.entity_id == observation.id,
                )
                .all()
            )
            fixed_versions = sorted(
                {value.fixed_version for value in ranges if value.fixed_version}
            )
            severity = ""
            if vulnerability and vulnerability.severity.get("ghsa"):
                severity = vulnerability.severity["ghsa"][0].get("severity") or ""
            records.append(
                {
                    "review_id": f"fix:{observation.id}",
                    "observation_id": observation.id,
                    "project_id": observation.project_id,
                    "vulnerability_id": observation.vulnerability_id,
                    "publication_at": observation.publication_at.isoformat()
                    if observation.publication_at
                    else "",
                    "publication_source": observation.publication_source,
                    "severity": severity,
                    "year": observation.publication_at.year if observation.publication_at else "",
                    "classification": observation.classification,
                    "fixed_version": release.version if release else "",
                    "fixed_release_at": observation.fixed_release_at.isoformat()
                    if observation.fixed_release_at
                    else "",
                    "signed_delta_seconds": observation.signed_release_delta_seconds,
                    "affected_ranges": " | ".join(
                        f"{value.source_name}:"
                        f"{value.vulnerable_version_range or value.introduced or ''}.."
                        f"{value.fixed_version or ''}"
                        for value in ranges
                    ),
                    "fixed_versions": ";".join(fixed_versions),
                    "evidence_urls": ";".join(sorted({value.source_url for value in evidence})),
                    "mapping_method": observation.mapping_method,
                    "branch_count": len(fixed_versions),
                    "rank": hashlib.sha256(f"2026\0{observation.id}".encode()).hexdigest(),
                }
            )
    return records


def select_balanced(records: list[dict[str, Any]], target: int = 45) -> list[dict[str, Any]]:
    if len(records) <= target:
        exhaustive = list(records)
        for row in exhaustive:
            row["selection_reasons"] = "exhaustive"
        return sorted(exhaustive, key=lambda row: (row["project_id"], row["vulnerability_id"]))
    selected: dict[str, dict[str, Any]] = {}
    reasons: dict[str, set[str]] = defaultdict(set)

    def select(row: dict[str, Any], reason: str) -> None:
        selected[row["review_id"]] = row
        reasons[row["review_id"]].add(reason)

    by_class = defaultdict(list)
    by_project = defaultdict(list)
    for row in sorted(records, key=lambda value: value["rank"]):
        by_class[row["classification"]].append(row)
        by_project[row["project_id"]].append(row)
    for classification in sorted(by_class, key=lambda value: len(by_class[value])):
        select(by_class[classification][0], "rare_classification")
    for project_id in sorted(by_project):
        available = [row for row in by_project[project_id] if row["review_id"] not in selected]
        if available:
            select(available[0], "project_coverage")
    multi_branch = [row for row in records if row["branch_count"] > 1]
    for row in sorted(multi_branch, key=lambda value: value["rank"]):
        if sum("multi_branch" in values for values in reasons.values()) >= 5:
            break
        select(row, "multi_branch")
    while len(selected) < target:
        added = False
        for project_id in sorted(by_project):
            available = [row for row in by_project[project_id] if row["review_id"] not in selected]
            if available:
                select(available[0], "balanced_fill")
                added = True
                if len(selected) >= target:
                    break
        if not added:
            break
    output = []
    for review_id, row in selected.items():
        row["selection_reasons"] = ";".join(sorted(reasons[review_id]))
        output.append(row)
    return sorted(output, key=lambda row: (row["project_id"], row["vulnerability_id"]))


def omission_rows(config: LoadedConfig, raw_entries: list[Any]) -> list[dict[str, Any]]:
    frame_path = config.root / "data/processed/pilot-sampling-frame.json"
    frame = json.loads(frame_path.read_text())
    expected = {
        (entry["package_purl"], entry["repository_url"]): set(entry["advisory_ids"])
        for entry in frame["entries"]
        if any(
            project.package_purl == entry["package_purl"]
            and project.repository_url == entry["repository_url"]
            for project in config.sample
        )
    }
    collected: dict[str, set[str]] = defaultdict(set)
    root = config.raw_dir
    for entry in raw_entries:
        if entry.record_type != "ghsa_page":
            continue
        for advisory in json.loads((root / entry.storage_path).read_text()):
            collected[entry.project_id].add(advisory["ghsa_id"])
    rows = []
    for project in config.sample:
        expected_ids = expected.get((project.package_purl, project.repository_url), set())
        actual_ids = collected.get(project.project_id, set())
        missing = sorted(expected_ids - actual_ids)
        rows.append(
            {
                "review_id": f"omission:{project.project_id}",
                "project_id": project.project_id,
                "package_purl": project.package_purl,
                "expected_ghsa_ids": ";".join(sorted(expected_ids)),
                "collected_ghsa_ids": ";".join(sorted(actual_ids)),
                "missing_ghsa_ids": ";".join(missing),
                "unexpected_ghsa_ids": ";".join(sorted(actual_ids - expected_ids)),
                "enumeration_status": "complete" if not missing else "missing",
            }
        )
    return rows


def _project_package(session: Any, project_id: str) -> str:
    return session.get(Project, project_id).package_purl


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Prepare reproducible manual validation workbooks")
    parser.add_argument("--config", type=Path, default=Path("configs/pypi-pilot-study.yaml"))
    parser.add_argument("--target", type=int, default=45)
    args = parser.parse_args(argv)
    config = load_config(args.config)
    output = config.root / config.data.storage.validation_dir
    repository, metadata_manifest = prepare_repository_rows(config, output / "raw")
    write_review_csv(output / "repository-review.csv", repository)
    (output / "repository-metadata-manifest.json").write_text(
        json.dumps(metadata_manifest, indent=2, sort_keys=True) + "\n"
    )
    records = _observation_records(config)
    selected = select_balanced(records, args.target)
    write_review_csv(output / "fix-mapping-review.csv", selected)
    run_id, raw_entries = latest_snapshot(config.raw_dir, verify=False)
    omissions = omission_rows(config, raw_entries)
    write_review_csv(output / "omission-review.csv", omissions)
    metadata = {
        "schema_version": 1,
        "run_id": run_id,
        "seed": 2026,
        "eligible_observations": len(records),
        "selected_observations": len(selected),
        "repository_mappings": len(repository),
        "classification_counts": dict(Counter(row["classification"] for row in selected)),
        "project_counts": dict(Counter(row["project_id"] for row in selected)),
        "allowed_labels": LABELS,
        "review_fields": REVIEW_FIELDS,
        "label_preservation": "Existing review fields are preserved by review_id on regeneration",
        "recall_scope": (
            "Omission workbook measures GHSA advisory enumeration, not fix-mapping recall"
        ),
    }
    (output / "validation-sample.json").write_text(
        json.dumps(metadata, indent=2, sort_keys=True) + "\n"
    )
    print(f"Repository mappings: {len(repository)}")
    print(f"Selected remediation observations: {len(selected)}")
    print(f"Omission audits: {len(omissions)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
