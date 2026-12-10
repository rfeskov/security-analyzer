from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from observatory.normalization.repositories import github_repository
from observatory.review.rules import validate_cross_review_rows
from scripts.prepare_manual_validation import (
    REVIEW_FIELDS,
    _candidate_upstream_url,
    write_review_csv,
)
from scripts.score_manual_validation import read_rows, score_review_metadata, score_rows

CROSS_REVIEW_FIELDS = ["confirmed_repository_url", *REVIEW_FIELDS]


def write_json(path: Path, document: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(document, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def advisory_provenance(raw_dir: Path) -> dict[str, dict[str, Any]]:
    manifest = json.loads((raw_dir / "manifest.json").read_text(encoding="utf-8"))
    by_filename = {entry["path"]: entry for entry in manifest["pages"]}
    documents = {}
    for path in sorted(raw_dir.glob("page-*.json")):
        entry = by_filename[path.name]
        for advisory in json.loads(path.read_text(encoding="utf-8")):
            documents[advisory["ghsa_id"]] = {
                "references": advisory.get("references") or [],
                "raw_object_sha256": entry["sha256"],
                "raw_storage_path": path.name,
            }
    return documents


def registry_provenance(manifest_path: Path) -> dict[str, dict[str, Any]]:
    document = json.loads(manifest_path.read_text(encoding="utf-8"))
    documents = {}
    for entry in document["entries"]:
        if Path(entry["path"]).name != entry["path"]:
            raise ValueError(f"Unsafe registry metadata path: {entry['path']}")
        path = manifest_path.parent / entry["path"]
        content = path.read_bytes()
        if hashlib.sha256(content).hexdigest() != entry["sha256"]:
            raise ValueError(f"Registry metadata hash mismatch: {path}")
        documents[entry["package_purl"]] = {
            **entry,
            "metadata": json.loads(content),
        }
    return documents


def evidence_urls(
    entry: dict[str, Any], references: list[str], registry_metadata: dict[str, Any]
) -> list[str]:
    candidates = {
        entry["ghsa_candidate_repository_url"],
        *entry["registry_repository_urls"],
    }
    urls = set()
    for value in candidates:
        if candidate := _candidate_upstream_url(value):
            urls.add(candidate)
    for reference in references:
        candidate = _candidate_upstream_url(reference)
        if candidate and github_repository(candidate) in candidates:
            urls.add(candidate)
    info = registry_metadata.get("info") or {}
    registry_links = [info.get("home_page"), info.get("download_url")]
    for label, value in (info.get("project_urls") or {}).items():
        if label.casefold() not in {"sponsor", "sponsors", "donate", "donation", "funding"}:
            registry_links.append(value)
    for value in registry_links:
        if candidate := _candidate_upstream_url(value):
            urls.add(candidate)
    return sorted(urls)


def prepare_rows(
    report_path: Path,
    raw_dir: Path,
    registry_manifest: Path,
) -> list[dict[str, Any]]:
    report = json.loads(report_path.read_text(encoding="utf-8"))
    source_report_sha256 = hashlib.sha256(report_path.read_bytes()).hexdigest()
    advisories = advisory_provenance(raw_dir)
    registry = registry_provenance(registry_manifest)
    rows = []
    for entry in report["entries"]:
        if (
            not entry["research_eligible"]
            or entry["automatic_assessment"] != "registry_disagreement"
        ):
            continue
        advisory_id = entry["advisory_id"]
        purl = entry["package_purl"]
        if advisory_id not in advisories:
            raise ValueError(f"Missing GHSA provenance for {advisory_id}")
        if purl not in registry:
            raise ValueError(f"Missing registry provenance for {purl}")
        ghsa = advisories[advisory_id]
        registry_entry = registry[purl]
        rows.append(
            {
                "review_id": f"cross-repository:{advisory_id}:{purl}",
                "advisory_id": advisory_id,
                "cve_id": entry["cve_id"] or "",
                "summary": entry["summary"] or "",
                "package_purl": purl,
                "affected_packages": ";".join(
                    f"{package['ecosystem']}:{package['name']}"
                    for package in entry["affected_packages"]
                ),
                "affected_ranges": " | ".join(
                    f"{item['vulnerable_version_range'] or ''}..{item['fixed_version'] or ''}"
                    for item in entry["affected_ranges"]
                ),
                "ghsa_candidate_repository_url": entry["ghsa_candidate_repository_url"] or "",
                "registry_repository_urls": ";".join(entry["registry_repository_urls"]),
                "resolved_repository_url": entry["resolved_repository_url"] or "",
                "automatic_assessment": entry["automatic_assessment"],
                "mapping_status": entry["mapping_status"],
                "resolution_notes": entry["notes"],
                "ghsa_url": f"https://github.com/advisories/{advisory_id}",
                "pypi_metadata_url": registry_entry["url"],
                "candidate_upstream_urls": ";".join(
                    evidence_urls(entry, ghsa["references"], registry_entry["metadata"])
                ),
                "ghsa_raw_object_sha256": ghsa["raw_object_sha256"],
                "ghsa_raw_storage_path": ghsa["raw_storage_path"],
                "registry_raw_object_sha256": registry_entry["sha256"],
                "registry_raw_storage_path": registry_entry["path"],
                "source_report_sha256": source_report_sha256,
            }
        )
    return rows


def write_sample(path: Path, rows: list[dict[str, Any]], raw_dir: Path) -> None:
    write_json(
        path,
        {
            "schema_version": 1,
            "scope": (
                "Human review of GHSA candidate repositories for eligible cross-ecosystem "
                "registry_disagreement pairs. This is separate from fix-mapping recall."
            ),
            "label_target": (
                "correct means the GHSA candidate is valid for this package; incorrect means "
                "it is not. confirmed_repository_url records the independently selected repository."
            ),
            "eligible_pairs": len(rows),
            "unique_advisories": len({row["advisory_id"] for row in rows}),
            "unique_packages": len({row["package_purl"] for row in rows}),
            "review_fields": CROSS_REVIEW_FIELDS,
            "source_report_sha256": sorted({row["source_report_sha256"] for row in rows}),
            "raw_sampling_manifest_sha256": hashlib.sha256(
                (raw_dir / "manifest.json").read_bytes()
            ).hexdigest(),
            "label_preservation": (
                "Review fields and confirmed_repository_url are preserved by review_id"
            ),
        },
    )


def _limited_review_complete(review: dict[str, Any]) -> bool:
    return bool(
        review["eligible"] > 0
        and review["reviewed"] == review["eligible"]
        and review["all_human"]
        and review["evidence_complete"]
    )


def _review_ids(rows: list[dict[str, str]], label: str) -> list[str]:
    return sorted(row["review_id"] for row in rows if row["label"] == label)


def score_directory(directory: Path) -> dict[str, Any]:
    rows = read_rows(directory / "cross-ecosystem-review.csv")
    review = score_rows(rows)
    review.pop("recall")
    review.pop("recall_note")
    validate_cross_review_rows(rows)
    metadata = score_review_metadata(
        directory / "review-metadata.json",
        set(review["reviewer_ids"]),
    )
    ready = bool(
        review["all_decided"]
        and review["all_human"]
        and review["evidence_complete"]
        and metadata["complete"]
    )
    limited_ready = bool(_limited_review_complete(review) and metadata["complete"])
    remaining = []
    if not review["all_decided"]:
        remaining.append("Resolve every blank or uncertain cross-ecosystem review row.")
    if not review["all_human"] or not review["evidence_complete"]:
        remaining.append("Complete evidence-backed human review fields on every row.")
    if not metadata["complete"]:
        remaining.append("Complete reviewer independence and adjudication metadata.")
    status = (
        "ready_for_completion"
        if ready
        else "ready_with_limitations"
        if limited_ready
        else "in_progress"
    )
    return {
        "schema_version": 2,
        "status": status,
        "scope": "Human review of GHSA repository candidates; not fix-mapping recall",
        "repository_mapping": review,
        "review_metadata": metadata,
        "ready_for_completion": ready,
        "ready_with_limitations": limited_ready,
        "limitations": {
            "analysis_mode": (
                "standard" if ready else "exploratory_only" if limited_ready else "not_ready"
            ),
            "precision_scope": "Decided rows only",
            "uncertain_rows": _review_ids(rows, "uncertain"),
            "not_applicable_rows": _review_ids(rows, "not_applicable"),
        },
        "remaining_requirements": remaining,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Prepare and score cross-ecosystem human review")
    parser.add_argument(
        "--report",
        type=Path,
        default=Path("data/reports/cross-ecosystem-repository-resolutions.json"),
    )
    parser.add_argument("--raw-dir", type=Path, default=Path("data/raw/pilot-sampling"))
    parser.add_argument(
        "--registry-manifest",
        type=Path,
        default=Path("data/raw/pilot-registry/manifest.json"),
    )
    parser.add_argument("--directory", type=Path, default=Path("data/pilot/validation"))
    parser.add_argument("--score-only", action="store_true")
    args = parser.parse_args(argv)
    args.directory.mkdir(parents=True, exist_ok=True)
    if not args.score_only:
        rows = prepare_rows(args.report, args.raw_dir, args.registry_manifest)
        write_review_csv(
            args.directory / "cross-ecosystem-review.csv",
            rows,
            review_fields=CROSS_REVIEW_FIELDS,
        )
        write_sample(
            args.directory / "cross-ecosystem-review-sample.json",
            rows,
            args.raw_dir,
        )
        print(f"Cross-ecosystem repository mappings: {len(rows)}")
    document = score_directory(args.directory)
    destination = args.directory / "cross-ecosystem-quality.json"
    write_json(destination, document)
    print(f"Cross-ecosystem quality report: {destination}")
    print(f"Ready for completion: {document['ready_for_completion']}")
    print(f"Ready with limitations: {document['ready_with_limitations']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
