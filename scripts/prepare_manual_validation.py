from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from contextlib import nullcontext
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from observatory.collectors.http import HttpClient
from observatory.config import LoadedConfig, load_config
from observatory.normalization.packages import package_name
from observatory.normalization.repositories import pypi_metadata_url, resolve_repository
from observatory.storage.database import session_scope
from observatory.storage.models import (
    AffectedRange,
    Evidence,
    FixObservation,
    Project,
    Release,
    Vulnerability,
)
from observatory.storage.raw import RawEntry, latest_snapshot, sanitize_url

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
UPSTREAM_REVIEW_FIELDS = [
    "upstream_fixed_versions",
    "upstream_search_scope",
    *REVIEW_FIELDS,
]


def write_review_csv(
    path: Path,
    rows: list[dict[str, Any]],
    review_fields: list[str] | None = None,
) -> None:
    existing: dict[str, dict[str, str]] = {}
    if path.exists():
        with path.open(newline="", encoding="utf-8") as handle:
            existing = {row["review_id"]: row for row in csv.DictReader(handle)}
    preserved_fields = review_fields or REVIEW_FIELDS
    for row in rows:
        previous = existing.get(row["review_id"], {})
        for field in preserved_fields:
            row[field] = previous.get(field, "")
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(rows[0]) if rows else ["review_id", *REVIEW_FIELDS]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def prepare_repository_rows(
    config: LoadedConfig,
    raw_dir: Path,
    offline: bool = False,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    rows = []
    manifest_entries = []
    saved_entries = {}
    if offline:
        manifest_path = raw_dir.parent / "repository-metadata-manifest.json"
        document = json.loads(manifest_path.read_text(encoding="utf-8"))
        saved_entries = {entry["project_id"]: entry for entry in document["entries"]}
    raw_dir.mkdir(parents=True, exist_ok=True)
    with nullcontext() if offline else HttpClient(timeout_seconds=20, retry_attempts=3) as client:
        for project in config.sample:
            name = package_name(project.package_purl)
            url = pypi_metadata_url(project.package_purl)
            if client is None:
                saved = saved_entries.get(project.project_id)
                if saved is None:
                    raise ValueError(
                        f"No saved PyPI metadata for {project.project_id}; "
                        "run without --offline first"
                    )
                if saved["url"] != url or Path(saved["path"]).name != saved["path"]:
                    raise ValueError(f"Invalid saved PyPI metadata entry for {project.project_id}")
                path = raw_dir / saved["path"]
                content = path.read_bytes()
                status_code = saved["http_status"]
                digest = hashlib.sha256(content).hexdigest()
                if digest != saved["sha256"]:
                    raise ValueError(f"Saved PyPI metadata hash mismatch: {path}")
                data = json.loads(content) if status_code == 200 else None
            else:
                result = client.get(url, allowed_statuses=(200, 404))
                content = result.content
                status_code = result.status_code
                data = result.data
                digest = hashlib.sha256(content).hexdigest()
                path = raw_dir / f"{name}-{digest[:12]}.json"
                path.write_bytes(content)
            metadata = data if status_code == 200 and isinstance(data, dict) else {}
            resolution = resolve_repository(project.package_purl, project.repository_url, metadata)
            registry = list(resolution.registry_candidates)
            rows.append(
                {
                    "review_id": f"repository:{project.project_id}",
                    "project_id": project.project_id,
                    "package_purl": project.package_purl,
                    "current_repository_url": project.repository_url,
                    "ghsa_source_repository_url": project.repository_url,
                    "registry_repository_urls": ";".join(registry),
                    "pypi_metadata_url": url,
                    "automatic_assessment": resolution.assessment,
                    "resolved_repository_url": resolution.repository_url or "",
                    "mapping_status": resolution.mapping_status,
                    "resolution_notes": resolution.notes,
                    "raw_object_sha256": digest,
                }
            )
            manifest_entries.append(
                {
                    "project_id": project.project_id,
                    "url": url,
                    "http_status": status_code,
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
            project = session.get(Project, observation.project_id)
            if project is None:
                raise ValueError(f"Observation {observation.id} has no project")
            release = (
                session.get(Release, observation.fixed_release_id)
                if observation.fixed_release_id
                else None
            )
            ranges = (
                session.query(AffectedRange)
                .filter(
                    AffectedRange.vulnerability_id == observation.vulnerability_id,
                    AffectedRange.package_purl == project.package_purl,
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
            vulnerability_aliases = {observation.vulnerability_id}
            if vulnerability:
                vulnerability_aliases.update(vulnerability.aliases)
                vulnerability_aliases.add(vulnerability.canonical_source_id)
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
                    "_observation_end": observation.observation_end.isoformat(),
                    "_repository_url": project.repository_url,
                    "_vulnerability_aliases": sorted(vulnerability_aliases),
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


def _candidate_upstream_url(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        return ""
    url = sanitize_url(value.strip())
    parts = urlsplit(url)
    host = (parts.hostname or "").casefold()
    if parts.scheme not in {"http", "https"} or not host or parts.username or parts.password:
        return ""
    if host in {
        "api.deps.dev",
        "deps.dev",
        "api.github.com",
        "api.osv.dev",
        "osv.dev",
        "nvd.nist.gov",
        "cve.org",
        "www.cve.org",
        "cve.mitre.org",
        "pypi.org",
    }:
        return ""
    if host in {"github.com", "www.github.com"} and (
        parts.path == "/advisories" or parts.path.startswith("/advisories/")
    ):
        return ""
    return url


def _upstream_references(
    raw_entries: list[RawEntry], raw_root: Path
) -> dict[tuple[str, str], set[str]]:
    references: dict[tuple[str, str], set[str]] = defaultdict(set)

    def add(project_id: str, aliases: set[str], urls: list[Any]) -> None:
        candidates = {url for value in urls if (url := _candidate_upstream_url(value))}
        for alias in aliases:
            if alias:
                references[(project_id, alias)].update(candidates)

    for entry in raw_entries:
        if entry.record_type not in {"ghsa_page", "osv_advisory"}:
            continue
        payload = json.loads((raw_root / entry.storage_path).read_text(encoding="utf-8"))
        if entry.record_type == "ghsa_page":
            advisories = payload if isinstance(payload, list) else []
            for advisory in advisories:
                aliases = {
                    value
                    for value in (advisory.get("ghsa_id"), advisory.get("cve_id"))
                    if isinstance(value, str)
                }
                aliases.update(
                    identifier["value"]
                    for identifier in advisory.get("identifiers") or []
                    if isinstance(identifier.get("value"), str)
                )
                add(entry.project_id, aliases, advisory.get("references") or [])
            continue
        if not isinstance(payload, dict):
            continue
        aliases = {value for value in [payload.get("id"), *(payload.get("aliases") or [])] if value}
        urls: list[Any] = [
            reference.get("url")
            for reference in payload.get("references") or []
            if isinstance(reference, dict)
        ]
        urls.extend(
            version_range.get("repo")
            for affected in payload.get("affected") or []
            for version_range in affected.get("ranges") or []
            if version_range.get("type") == "GIT"
        )
        add(entry.project_id, aliases, urls)
    return references


def upstream_omission_rows(
    records: list[dict[str, Any]],
    references: dict[tuple[str, str], set[str]],
) -> list[dict[str, Any]]:
    rows = []
    for record in records:
        candidates = {_candidate_upstream_url(record["_repository_url"])}
        for alias in record["_vulnerability_aliases"]:
            candidates.update(references.get((record["project_id"], alias), set()))
        rows.append(
            {
                "review_id": f"fix-omission:{record['observation_id']}",
                "observation_id": record["observation_id"],
                "project_id": record["project_id"],
                "vulnerability_id": record["vulnerability_id"],
                "observation_end": record["_observation_end"],
                "repository_url": record["_repository_url"],
                "collected_fixed_versions": record["fixed_versions"],
                "candidate_upstream_urls": ";".join(sorted(filter(None, candidates))),
                "upstream_fixed_versions": "",
                "upstream_search_scope": "",
            }
        )
    return sorted(rows, key=lambda row: (row["project_id"], row["vulnerability_id"]))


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
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Reuse hash-checked saved PyPI metadata without network requests",
    )
    args = parser.parse_args(argv)
    config = load_config(args.config)
    output = config.root / config.data.storage.validation_dir
    repository, metadata_manifest = prepare_repository_rows(
        config, output / "raw", offline=args.offline
    )
    write_review_csv(output / "repository-review.csv", repository)
    (output / "repository-metadata-manifest.json").write_text(
        json.dumps(metadata_manifest, indent=2, sort_keys=True) + "\n"
    )
    records = _observation_records(config)
    selected = select_balanced(records, args.target)
    public_selected = [
        {key: value for key, value in row.items() if not key.startswith("_")} for row in selected
    ]
    write_review_csv(output / "fix-mapping-review.csv", public_selected)
    run_id, raw_entries = latest_snapshot(config.raw_dir, verify=False)
    omissions = omission_rows(config, raw_entries)
    write_review_csv(output / "omission-review.csv", omissions)
    upstream = upstream_omission_rows(records, _upstream_references(raw_entries, config.raw_dir))
    write_review_csv(
        output / "fix-omission-review.csv",
        upstream,
        review_fields=UPSTREAM_REVIEW_FIELDS,
    )
    review_metadata_path = output / "review-metadata.json"
    if not review_metadata_path.exists():
        review_metadata_path.write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "independent_reviewers": [],
                    "adjudication_procedure": "",
                    "disagreements": [],
                    "adjudication_complete": False,
                },
                indent=2,
                sort_keys=True,
            )
            + "\n",
            encoding="utf-8",
        )
    metadata = {
        "schema_version": 2,
        "run_id": run_id,
        "seed": 2026,
        "eligible_observations": len(records),
        "selected_observations": len(selected),
        "upstream_omission_observations": len(upstream),
        "repository_mappings": len(repository),
        "classification_counts": dict(Counter(row["classification"] for row in selected)),
        "project_counts": dict(Counter(row["project_id"] for row in selected)),
        "allowed_labels": LABELS,
        "review_fields": REVIEW_FIELDS,
        "upstream_review_fields": UPSTREAM_REVIEW_FIELDS,
        "review_metadata_file": "review-metadata.json",
        "label_preservation": "Existing review fields are preserved by review_id on regeneration",
        "recall_scope": (
            "GHSA omission workbook measures advisory enumeration; exhaustive upstream "
            "fix-omission workbook measures version-level fix-mapping recall"
        ),
    }
    (output / "validation-sample.json").write_text(
        json.dumps(metadata, indent=2, sort_keys=True) + "\n"
    )
    print(f"Repository mappings: {len(repository)}")
    print(f"Selected remediation observations: {len(selected)}")
    print(f"GHSA omission audits: {len(omissions)}")
    print(f"Upstream fix-omission audits: {len(upstream)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
