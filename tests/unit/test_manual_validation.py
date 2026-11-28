from __future__ import annotations

import csv

import pytest
from scripts.prepare_manual_validation import (
    registry_repositories,
    select_balanced,
    write_review_csv,
)
from scripts.score_manual_validation import score_directory, score_rows


def record(index, project, classification):
    return {
        "review_id": f"fix:{index}",
        "project_id": project,
        "vulnerability_id": f"CVE-{index}",
        "classification": classification,
        "branch_count": 1,
        "rank": f"{index:064d}",
    }


def test_balanced_selection_covers_projects_and_rare_classes():
    records = [record(index, "a", "fix_before_publication") for index in range(6)]
    records += [record(index, "b", "fixed_release_time_unknown") for index in range(6, 10)]
    records += [
        record(10, "c", "fix_after_publication"),
        record(11, "c", "no_fixed_release_observed"),
    ]
    selected = select_balanced(records, 8)
    assert len(selected) == 8
    assert {row["project_id"] for row in selected} == {"a", "b", "c"}
    assert "fix_after_publication" in {row["classification"] for row in selected}


def test_regeneration_preserves_existing_review_labels(tmp_path):
    path = tmp_path / "review.csv"
    rows = [{"review_id": "repository:a", "project_id": "a"}]
    write_review_csv(path, rows)
    with path.open(newline="", encoding="utf-8") as handle:
        labeled = list(csv.DictReader(handle))
    labeled[0].update({"label": "correct", "reviewer_id": "reviewer", "reviewer_type": "human"})
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(labeled[0]))
        writer.writeheader()
        writer.writerows(labeled)
    write_review_csv(path, [{"review_id": "repository:a", "project_id": "a"}])
    with path.open(newline="", encoding="utf-8") as handle:
        regenerated = list(csv.DictReader(handle))
    assert regenerated[0]["label"] == "correct"
    assert regenerated[0]["reviewer_type"] == "human"


def test_precision_is_reported_without_inventing_recall():
    rows = [
        {"label": "correct", "reviewer_id": "r", "reviewer_type": "human"},
        {"label": "incorrect", "reviewer_id": "r", "reviewer_type": "human"},
        {"label": "uncertain", "reviewer_id": "r", "reviewer_type": "human"},
        {"label": "", "reviewer_id": "", "reviewer_type": ""},
    ]
    result = score_rows(rows)
    assert result["precision"] == 0.5
    assert result["coverage"] == 0.75
    assert result["recall"] is None
    assert result["all_decided"] is False


def test_invalid_label_is_rejected():
    with pytest.raises(ValueError, match="Invalid labels"):
        score_rows([{"label": "approved", "reviewer_id": "r", "reviewer_type": "agent"}])


def write_labeled(path, review_id, label="correct"):
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["review_id", "label", "reviewer_id", "reviewer_type"],
        )
        writer.writeheader()
        writer.writerow(
            {"review_id": review_id, "label": label, "reviewer_id": "r", "reviewer_type": "human"}
        )


def test_enumeration_recall_has_explicitly_narrow_scope(tmp_path):
    write_labeled(tmp_path / "repository-review.csv", "repository:a")
    write_labeled(tmp_path / "fix-mapping-review.csv", "fix:a")
    with (tmp_path / "omission-review.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["expected_ghsa_ids", "missing_ghsa_ids"],
        )
        writer.writeheader()
        writer.writerow({"expected_ghsa_ids": "a;b", "missing_ghsa_ids": ""})
    result = score_directory(tmp_path)
    assert result["advisory_enumeration"]["recall"] == 1
    assert "not vulnerability-to-fix" in result["advisory_enumeration"]["scope"]
    assert result["ready_for_completion"] is True


def test_registry_sponsor_links_are_not_source_repositories():
    metadata = {
        "info": {
            "project_urls": {
                "Sponsor": "https://github.com/sponsors/example",
                "Source": "https://github.com/example/project",
            }
        }
    }
    assert registry_repositories(metadata) == ["https://github.com/example/project"]
    assert (
        registry_repositories(
            {"info": {"project_urls": {"Sponsor": "https://github.com/sponsors/example"}}}
        )
        == []
    )
