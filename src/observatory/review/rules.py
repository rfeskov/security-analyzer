from __future__ import annotations

from dataclasses import dataclass

from observatory.normalization.repositories import github_repository


@dataclass(frozen=True)
class VersionComparison:
    matches: bool
    true_positive: int
    false_positive: int
    false_negative: int


def split_versions(value: str) -> set[str]:
    return {version.strip() for version in value.split(";") if version.strip()}


def compare_upstream_versions(row: dict[str, str]) -> VersionComparison:
    collected = split_versions(row["collected_fixed_versions"])
    upstream = split_versions(row["upstream_fixed_versions"])
    return VersionComparison(
        collected == upstream,
        len(collected & upstream),
        len(collected - upstream),
        len(upstream - collected),
    )


def upstream_label_is_consistent(row: dict[str, str]) -> bool:
    comparison = compare_upstream_versions(row)
    label = row["label"]
    error_type = row.get("error_type", "")
    if label == "correct" and not comparison.matches:
        return False
    return not (
        label == "incorrect"
        and comparison.matches
        and error_type in {"", "incomplete_mapping", "incorrect_fixed_version"}
    )


def validate_upstream_review_row(row: dict[str, str]) -> None:
    if not upstream_label_is_consistent(row):
        raise ValueError(f"Inconsistent upstream audit labels: ['{row['review_id']}']")


def validate_cross_review_rows(rows: list[dict[str, str]]) -> None:
    inconsistent = []
    for row in rows:
        label = row["label"]
        if label not in {"correct", "incorrect"}:
            continue
        confirmed = row.get("confirmed_repository_url", "")
        normalized = github_repository(confirmed) if confirmed else None
        if confirmed and normalized is None:
            raise ValueError(f"Invalid confirmed repository URL: {row['review_id']}")
        ghsa = github_repository(row["ghsa_candidate_repository_url"])
        if label == "correct" and (normalized is None or normalized != ghsa):
            inconsistent.append(row["review_id"])
        if label == "incorrect" and normalized is not None and normalized == ghsa:
            inconsistent.append(row["review_id"])
    if inconsistent:
        raise ValueError(f"Inconsistent cross-ecosystem review labels: {sorted(inconsistent)}")
