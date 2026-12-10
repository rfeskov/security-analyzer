from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any

from observatory.review.rules import compare_upstream_versions, upstream_label_is_consistent

LABELS = {"correct", "incorrect", "uncertain", "not_applicable"}
REVIEWER_TYPES = {"human", "agent"}
REVIEW_METADATA_FIELDS = ("reviewer_id", "evidence_url", "notes", "validated_at")
UPSTREAM_AUDIT_FIELDS = (
    "collected_fixed_versions",
    "upstream_fixed_versions",
    "upstream_search_scope",
)


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def score_rows(rows: list[dict[str, str]]) -> dict[str, Any]:
    unknown_fields = sorted(
        {
            field
            for row in rows
            for field in ("reviewer_id", "reviewer_type", "label")
            if field not in row
        }
    )
    if unknown_fields:
        raise ValueError(f"Missing review fields: {unknown_fields}")
    invalid = sorted({row["label"] for row in rows if row["label"] and row["label"] not in LABELS})
    if invalid:
        raise ValueError(f"Invalid labels: {invalid}")
    invalid_reviewers = sorted(
        {
            row["reviewer_type"]
            for row in rows
            if row["reviewer_type"] and row["reviewer_type"] not in REVIEWER_TYPES
        }
    )
    if invalid_reviewers:
        raise ValueError(f"Invalid reviewer types: {invalid_reviewers}")
    total = len(rows)
    counts = Counter(row["label"] for row in rows)
    labeled = [row for row in rows if row["label"]]
    reviewed = len(labeled)
    decided = counts["correct"] + counts["incorrect"]
    reviewer_types = Counter(row["reviewer_type"] or "unassigned" for row in rows)
    evidence_complete = (
        total > 0
        and reviewed == total
        and all(
            all(row.get(field, "").strip() for field in REVIEW_METADATA_FIELDS) for row in labeled
        )
    )
    return {
        "eligible": total,
        "reviewed": reviewed,
        "coverage": reviewed / total if total else None,
        "correct": counts["correct"],
        "incorrect": counts["incorrect"],
        "uncertain": counts["uncertain"],
        "not_applicable": counts["not_applicable"],
        "precision": counts["correct"] / decided if decided else None,
        "recall": None,
        "recall_note": "Not estimated without an exhaustive fix-mapping omission audit",
        "reviewer_types": dict(sorted(reviewer_types.items())),
        "reviewer_ids": sorted({row["reviewer_id"] for row in labeled if row["reviewer_id"]}),
        "all_decided": total > 0 and reviewed == total and counts["uncertain"] == 0,
        "all_human": total > 0
        and reviewed == total
        and all(row["reviewer_type"] == "human" for row in labeled),
        "evidence_complete": evidence_complete,
    }


def score_upstream_omissions(
    rows: list[dict[str, str]], workbook_present: bool = True
) -> dict[str, Any]:
    review = score_rows(rows)
    missing_fields = sorted(
        {field for row in rows for field in UPSTREAM_AUDIT_FIELDS if field not in row}
    )
    if missing_fields:
        raise ValueError(f"Missing upstream audit fields: {missing_fields}")
    true_positive = 0
    false_positive = 0
    false_negative = 0
    inconsistent = []
    missing_scope = []
    for row in rows:
        label = row["label"]
        if label and not row["upstream_search_scope"].strip():
            missing_scope.append(row["review_id"])
        if label not in {"correct", "incorrect"}:
            continue
        comparison = compare_upstream_versions(row)
        if not upstream_label_is_consistent(row):
            inconsistent.append(row["review_id"])
        true_positive += comparison.true_positive
        false_positive += comparison.false_positive
        false_negative += comparison.false_negative
    if inconsistent:
        raise ValueError(f"Inconsistent upstream audit labels: {sorted(inconsistent)}")
    counts_complete = bool(
        workbook_present
        and review["all_decided"]
        and review["evidence_complete"]
        and not missing_scope
    )
    precision_denominator = true_positive + false_positive
    recall_denominator = true_positive + false_negative
    return {
        **review,
        "workbook_present": workbook_present,
        "true_positive_versions": true_positive,
        "false_positive_versions": false_positive,
        "false_negative_versions": false_negative,
        "precision": true_positive / precision_denominator
        if counts_complete and precision_denominator
        else None,
        "recall": true_positive / recall_denominator
        if counts_complete and recall_denominator
        else None,
        "recall_note": (
            "Version-level recall over the exhaustive upstream audit"
            if counts_complete
            else "Not estimated until every eligible observation has a resolved upstream audit"
        ),
        "counts_complete": counts_complete,
        "search_scope_complete": not missing_scope,
        "rows_missing_search_scope": sorted(missing_scope),
        "scope": (
            "Exhaustive version-level fix mapping audit over every eligible pilot observation; "
            "upstream_fixed_versions is the independently established complete upstream set"
        ),
    }


def score_review_metadata(path: Path, reviewer_ids: set[str]) -> dict[str, Any]:
    if not path.exists():
        return {
            "complete": False,
            "independent_reviewers": [],
            "adjudication_complete": False,
            "disagreement_count": 0,
            "issues": ["Review metadata file is missing"],
        }
    document = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(document, dict):
        raise ValueError("Review metadata must be a JSON object")
    raw_reviewers = document.get("independent_reviewers", [])
    raw_disagreements = document.get("disagreements", [])
    procedure = document.get("adjudication_procedure", "")
    if not isinstance(raw_reviewers, list) or not isinstance(raw_disagreements, list):
        raise ValueError("Independent reviewers and disagreements must be lists")
    if not isinstance(procedure, str):
        raise ValueError("Adjudication procedure must be a string")
    independent = set()
    for entry in raw_reviewers:
        if not isinstance(entry, dict) or not isinstance(entry.get("reviewer_id"), str):
            raise ValueError("Each independent reviewer requires a reviewer_id")
        if entry.get("independent_from_implementation") is True:
            independent.add(entry["reviewer_id"])
    required_disagreement_fields = (
        "review_id",
        "adjudicator_id",
        "resolution",
        "evidence_url",
        "adjudicated_at",
    )
    incomplete_disagreements = [
        index
        for index, entry in enumerate(raw_disagreements)
        if not isinstance(entry, dict)
        or any(
            not isinstance(entry.get(field), str) or not entry[field].strip()
            for field in required_disagreement_fields
        )
    ]
    issues = []
    missing_reviewers = sorted(reviewer_ids - independent)
    if missing_reviewers:
        issues.append(f"Reviewers without independence attestation: {missing_reviewers}")
    if not procedure.strip():
        issues.append("Adjudication procedure is not documented")
    if document.get("adjudication_complete") is not True:
        issues.append("Adjudication is not marked complete")
    if incomplete_disagreements:
        issues.append(f"Incomplete disagreement records at indexes: {incomplete_disagreements}")
    return {
        "complete": not issues,
        "independent_reviewers": sorted(independent),
        "adjudication_complete": document.get("adjudication_complete") is True,
        "disagreement_count": len(raw_disagreements),
        "issues": issues,
    }


def _review_complete(review: dict[str, Any]) -> bool:
    return bool(review["all_decided"] and review["all_human"] and review["evidence_complete"])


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
    repository_rows = read_rows(directory / "repository-review.csv")
    fix_mapping_rows = read_rows(directory / "fix-mapping-review.csv")
    upstream_path = directory / "fix-omission-review.csv"
    upstream_rows = read_rows(upstream_path) if upstream_path.exists() else []
    repository = score_rows(repository_rows)
    fix_mapping = score_rows(fix_mapping_rows)
    omission_rows = read_rows(directory / "omission-review.csv")
    upstream = score_upstream_omissions(
        upstream_rows,
        workbook_present=upstream_path.exists(),
    )
    reviewer_ids = set(repository["reviewer_ids"])
    reviewer_ids.update(fix_mapping["reviewer_ids"])
    reviewer_ids.update(upstream["reviewer_ids"])
    review_metadata = score_review_metadata(directory / "review-metadata.json", reviewer_ids)
    expected = sum(
        len([value for value in row["expected_ghsa_ids"].split(";") if value])
        for row in omission_rows
    )
    missing = sum(
        len([value for value in row["missing_ghsa_ids"].split(";") if value])
        for row in omission_rows
    )
    enumeration = {
        "expected_advisories": expected,
        "missing_advisories": missing,
        "recall": (expected - missing) / expected if expected else None,
        "complete": expected > 0 and missing == 0,
        "scope": "GHSA advisory enumeration only; not vulnerability-to-fix mapping recall",
    }
    if upstream["counts_complete"]:
        fix_mapping["recall"] = upstream["recall"]
        fix_mapping["recall_note"] = upstream["recall_note"]
    ready = bool(
        _review_complete(repository)
        and _review_complete(fix_mapping)
        and _review_complete(upstream)
        and upstream["counts_complete"]
        and enumeration["complete"]
        and review_metadata["complete"]
    )
    limited_ready = bool(
        _limited_review_complete(repository)
        and _limited_review_complete(fix_mapping)
        and _limited_review_complete(upstream)
        and upstream["workbook_present"]
        and upstream["search_scope_complete"]
        and enumeration["complete"]
        and review_metadata["complete"]
    )
    remaining = []
    if not repository["all_decided"] or not fix_mapping["all_decided"]:
        remaining.append("Resolve every unlabeled or uncertain selected review row.")
    if not _review_complete(repository) or not _review_complete(fix_mapping):
        remaining.append(
            "Complete evidence-backed independent human review of both mapping samples."
        )
    if not upstream["counts_complete"]:
        remaining.append("Complete the exhaustive upstream fix-mapping omission audit.")
    elif not _review_complete(upstream):
        remaining.append("Confirm the upstream omission audit with independent human reviewers.")
    if not enumeration["complete"]:
        remaining.append("Resolve missing GHSA advisories in the enumeration frame.")
    if not review_metadata["complete"]:
        remaining.append("Document reviewer independence and disagreements/adjudication.")
    status = (
        "ready_for_completion"
        if ready
        else "ready_with_limitations"
        if limited_ready
        else "in_progress"
    )
    return {
        "schema_version": 3,
        "status": status,
        "repository_mapping": repository,
        "fix_mapping": fix_mapping,
        "advisory_enumeration": enumeration,
        "upstream_fix_omission": upstream,
        "review_metadata": review_metadata,
        "ready_for_completion": ready,
        "ready_with_limitations": limited_ready,
        "limitations": {
            "analysis_mode": (
                "standard" if ready else "exploratory_only" if limited_ready else "not_ready"
            ),
            "precision_scope": "Decided rows only",
            "uncertain_rows": {
                "repository_mapping": _review_ids(repository_rows, "uncertain"),
                "fix_mapping": _review_ids(fix_mapping_rows, "uncertain"),
                "upstream_fix_omission": _review_ids(upstream_rows, "uncertain"),
            },
            "not_applicable_rows": {
                "repository_mapping": _review_ids(repository_rows, "not_applicable"),
                "fix_mapping": _review_ids(fix_mapping_rows, "not_applicable"),
                "upstream_fix_omission": _review_ids(upstream_rows, "not_applicable"),
            },
            "recall_estimated": upstream["counts_complete"],
        },
        "remaining_requirements": remaining,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Score manual validation labels and coverage")
    parser.add_argument("--directory", type=Path, default=Path("data/pilot/validation"))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    document = score_directory(args.directory)
    destination = args.output or args.directory / "quality-report.json"
    destination.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Validation quality report: {destination}")
    print(f"Ready for completion: {document['ready_for_completion']}")
    print(f"Ready with limitations: {document['ready_with_limitations']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
