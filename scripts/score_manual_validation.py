from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any

LABELS = {"correct", "incorrect", "uncertain", "not_applicable"}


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
    total = len(rows)
    counts = Counter(row["label"] for row in rows)
    reviewed = sum(bool(row["label"]) for row in rows)
    decided = counts["correct"] + counts["incorrect"]
    reviewer_types = Counter(row["reviewer_type"] or "unassigned" for row in rows)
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
        "all_decided": total > 0 and decided == total,
    }


def score_directory(directory: Path) -> dict[str, Any]:
    repository = score_rows(read_rows(directory / "repository-review.csv"))
    fix_mapping = score_rows(read_rows(directory / "fix-mapping-review.csv"))
    omission_rows = read_rows(directory / "omission-review.csv")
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
        "scope": "GHSA advisory enumeration only; not vulnerability-to-fix mapping recall",
    }
    ready = repository["all_decided"] and fix_mapping["all_decided"] and missing == 0
    return {
        "schema_version": 1,
        "status": "ready_for_completion" if ready else "in_progress",
        "repository_mapping": repository,
        "fix_mapping": fix_mapping,
        "advisory_enumeration": enumeration,
        "ready_for_completion": ready,
        "remaining_requirements": [
            "Resolve every unlabeled or uncertain selected review row.",
            "Independently assess fix-mapping omissions before reporting recall.",
            "Document reviewer independence and disagreements/adjudication.",
        ],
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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
