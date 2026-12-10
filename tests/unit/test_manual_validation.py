from __future__ import annotations

import csv
import hashlib
import json
from types import SimpleNamespace

import pytest
from scripts.prepare_manual_validation import (
    UPSTREAM_REVIEW_FIELDS,
    prepare_repository_rows,
    select_balanced,
    upstream_omission_rows,
    write_review_csv,
)
from scripts.score_manual_validation import score_directory, score_rows, score_upstream_omissions

from observatory.normalization.repositories import registry_repositories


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


def write_labeled(path, review_id, label="correct", reviewer_type="human"):
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "review_id",
                "label",
                "reviewer_id",
                "reviewer_type",
                "evidence_url",
                "notes",
                "validated_at",
            ],
        )
        writer.writeheader()
        writer.writerow(
            {
                "review_id": review_id,
                "label": label,
                "reviewer_id": "r",
                "reviewer_type": reviewer_type,
                "evidence_url": "https://example.org/evidence",
                "notes": "Reviewed against saved evidence.",
                "validated_at": "2026-12-07T00:00:00+00:00",
            }
        )


def write_enumeration(path):
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["expected_ghsa_ids", "missing_ghsa_ids"],
        )
        writer.writeheader()
        writer.writerow({"expected_ghsa_ids": "a;b", "missing_ghsa_ids": ""})


def write_upstream_audit(path, reviewer_type="human"):
    with path.open("w", newline="", encoding="utf-8") as handle:
        fields = [
            "review_id",
            "collected_fixed_versions",
            "upstream_fixed_versions",
            "upstream_search_scope",
            "label",
            "reviewer_id",
            "reviewer_type",
            "evidence_url",
            "notes",
            "validated_at",
        ]
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerow(
            {
                "review_id": "fix-omission:a",
                "collected_fixed_versions": "1.0;1.1",
                "upstream_fixed_versions": "1.0;1.1;1.2",
                "upstream_search_scope": "All upstream releases, tags and changelog through cutoff",
                "label": "incorrect",
                "reviewer_id": "r",
                "reviewer_type": reviewer_type,
                "evidence_url": "https://example.org/releases/1.2",
                "notes": "Version 1.2 was omitted by the automated mapping.",
                "validated_at": "2026-12-07T00:00:00+00:00",
            }
        )


def write_review_metadata(path):
    path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "independent_reviewers": [
                    {"reviewer_id": "r", "independent_from_implementation": True}
                ],
                "adjudication_procedure": "Independent reviewer resolves source disagreements.",
                "disagreements": [],
                "adjudication_complete": True,
            }
        ),
        encoding="utf-8",
    )


def complete_validation_directory(directory, reviewer_type="human"):
    write_labeled(directory / "repository-review.csv", "repository:a", reviewer_type=reviewer_type)
    write_labeled(directory / "fix-mapping-review.csv", "fix:a", reviewer_type=reviewer_type)
    write_enumeration(directory / "omission-review.csv")
    write_upstream_audit(directory / "fix-omission-review.csv", reviewer_type=reviewer_type)
    write_review_metadata(directory / "review-metadata.json")


def test_enumeration_recall_has_explicitly_narrow_scope(tmp_path):
    write_labeled(tmp_path / "repository-review.csv", "repository:a")
    write_labeled(tmp_path / "fix-mapping-review.csv", "fix:a")
    write_enumeration(tmp_path / "omission-review.csv")
    result = score_directory(tmp_path)
    assert result["advisory_enumeration"]["recall"] == 1
    assert "not vulnerability-to-fix" in result["advisory_enumeration"]["scope"]
    assert result["upstream_fix_omission"]["workbook_present"] is False
    assert result["ready_for_completion"] is False
    assert result["limitations"]["analysis_mode"] == "not_ready"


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


def test_version_level_recall_and_completion_require_all_gates(tmp_path):
    complete_validation_directory(tmp_path)
    result = score_directory(tmp_path)
    audit = result["upstream_fix_omission"]
    assert audit["true_positive_versions"] == 2
    assert audit["false_positive_versions"] == 0
    assert audit["false_negative_versions"] == 1
    assert audit["recall"] == pytest.approx(2 / 3)
    assert result["fix_mapping"]["recall"] == pytest.approx(2 / 3)
    assert result["review_metadata"]["complete"] is True
    assert result["ready_for_completion"] is True
    assert result["ready_with_limitations"] is True
    assert result["status"] == "ready_for_completion"
    assert result["limitations"]["analysis_mode"] == "standard"


def test_agent_only_audit_is_preliminary_and_cannot_complete_validation(tmp_path):
    complete_validation_directory(tmp_path, reviewer_type="agent")
    result = score_directory(tmp_path)
    assert result["upstream_fix_omission"]["recall"] == pytest.approx(2 / 3)
    assert result["upstream_fix_omission"]["all_human"] is False
    assert result["ready_for_completion"] is False
    assert result["ready_with_limitations"] is False


def test_uncertain_rows_allow_limited_readiness_but_not_strict_completion(tmp_path):
    complete_validation_directory(tmp_path)
    with (tmp_path / "fix-mapping-review.csv").open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        fields = reader.fieldnames
        rows = list(reader)
    rows[0]["label"] = "uncertain"
    with (tmp_path / "fix-mapping-review.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    with (tmp_path / "fix-omission-review.csv").open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        fields = reader.fieldnames
        rows = list(reader)
    rows[0]["label"] = "uncertain"
    with (tmp_path / "fix-omission-review.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    result = score_directory(tmp_path)
    assert result["fix_mapping"]["all_decided"] is False
    assert result["fix_mapping"]["all_human"] is True
    assert result["upstream_fix_omission"]["all_human"] is True
    assert result["upstream_fix_omission"]["counts_complete"] is False
    assert result["fix_mapping"]["recall"] is None
    assert result["ready_for_completion"] is False
    assert result["ready_with_limitations"] is True
    assert result["status"] == "ready_with_limitations"
    assert result["limitations"]["analysis_mode"] == "exploratory_only"
    assert result["limitations"]["uncertain_rows"]["fix_mapping"] == ["fix:a"]
    assert result["limitations"]["uncertain_rows"]["upstream_fix_omission"] == ["fix-omission:a"]
    assert result["limitations"]["recall_estimated"] is False


def test_limited_readiness_still_requires_review_metadata(tmp_path):
    complete_validation_directory(tmp_path)
    (tmp_path / "review-metadata.json").write_text(
        json.dumps({"independent_reviewers": [], "adjudication_complete": False}),
        encoding="utf-8",
    )
    result = score_directory(tmp_path)
    assert result["ready_for_completion"] is False
    assert result["ready_with_limitations"] is False


def test_limited_readiness_requires_upstream_review(tmp_path):
    write_labeled(tmp_path / "repository-review.csv", "repository:a")
    write_labeled(tmp_path / "fix-mapping-review.csv", "fix:a")
    write_enumeration(tmp_path / "omission-review.csv")
    write_review_metadata(tmp_path / "review-metadata.json")
    result = score_directory(tmp_path)
    assert result["upstream_fix_omission"]["workbook_present"] is False
    assert result["ready_with_limitations"] is False


def test_upstream_audit_rejects_label_that_contradicts_versions():
    rows = [
        {
            "review_id": "fix-omission:a",
            "collected_fixed_versions": "1.0",
            "upstream_fixed_versions": "1.0;1.1",
            "upstream_search_scope": "All releases and changelog",
            "label": "correct",
            "reviewer_id": "r",
            "reviewer_type": "human",
            "evidence_url": "https://example.org/changelog",
            "notes": "Audited.",
            "validated_at": "2026-12-07T00:00:00+00:00",
        }
    ]
    with pytest.raises(ValueError, match="Inconsistent upstream audit labels"):
        score_upstream_omissions(rows)


def test_repository_error_is_allowed_when_fixed_versions_match():
    rows = [
        {
            "review_id": "fix-omission:paramiko",
            "collected_fixed_versions": "2.10.1;2.9.3",
            "upstream_fixed_versions": "2.10.1;2.9.3",
            "upstream_search_scope": "Upstream advisory, releases and PyPI history",
            "label": "incorrect",
            "error_type": "incorrect_repository_mapping",
            "reviewer_id": "r",
            "reviewer_type": "human",
            "evidence_url": "https://example.org/upstream",
            "notes": "Fixed versions match, but the maintenance repository is wrong.",
            "validated_at": "2026-12-09T00:00:00+00:00",
        }
    ]
    result = score_upstream_omissions(rows)
    assert result["true_positive_versions"] == 2
    assert result["false_negative_versions"] == 0
    assert result["false_positive_versions"] == 0


def test_not_applicable_is_resolved_but_excluded_from_precision():
    rows = [
        {
            "label": "not_applicable",
            "reviewer_id": "r",
            "reviewer_type": "human",
            "evidence_url": "https://example.org/scope",
            "notes": "Outside the target population.",
            "validated_at": "2026-12-07T00:00:00+00:00",
        }
    ]
    result = score_rows(rows)
    assert result["all_decided"] is True
    assert result["precision"] is None
    assert result["coverage"] == 1


def test_upstream_workbook_covers_every_eligible_observation(tmp_path):
    records = [
        {
            "observation_id": "obs-a",
            "project_id": "project-a",
            "vulnerability_id": "CVE-1",
            "fixed_versions": "1.0;1.1",
            "_observation_end": "2026-01-01T00:00:00+00:00",
            "_repository_url": "https://github.com/example/project",
            "_vulnerability_aliases": ["CVE-1", "GHSA-a"],
        },
        {
            "observation_id": "obs-b",
            "project_id": "project-b",
            "vulnerability_id": "CVE-2",
            "fixed_versions": "",
            "_observation_end": "2026-01-01T00:00:00+00:00",
            "_repository_url": "https://github.com/example/other",
            "_vulnerability_aliases": ["CVE-2"],
        },
    ]
    references = {("project-a", "GHSA-a"): {"https://github.com/example/project/issues/1"}}
    rows = upstream_omission_rows(records, references)
    assert len(rows) == 2
    assert rows[0]["review_id"] == "fix-omission:obs-a"
    assert "https://github.com/example/project/issues/1" in rows[0]["candidate_upstream_urls"]
    path = tmp_path / "fix-omission-review.csv"
    write_review_csv(path, rows, review_fields=UPSTREAM_REVIEW_FIELDS)
    with path.open(newline="", encoding="utf-8") as handle:
        reviewed = list(csv.DictReader(handle))
    reviewed[0].update(
        {
            "upstream_fixed_versions": "1.0;1.1;1.2",
            "upstream_search_scope": "All releases",
            "label": "incorrect",
        }
    )
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(reviewed[0]))
        writer.writeheader()
        writer.writerows(reviewed)
    write_review_csv(path, rows, review_fields=UPSTREAM_REVIEW_FIELDS)
    with path.open(newline="", encoding="utf-8") as handle:
        regenerated = list(csv.DictReader(handle))
    assert regenerated[0]["upstream_fixed_versions"] == "1.0;1.1;1.2"
    assert regenerated[0]["upstream_search_scope"] == "All releases"
    assert regenerated[0]["label"] == "incorrect"


def test_offline_repository_preparation_reuses_and_verifies_saved_response(tmp_path, monkeypatch):
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    content = b'{"info":{"project_urls":{"Source":"https://github.com/example/project"}}}'
    digest = hashlib.sha256(content).hexdigest()
    filename = f"project-{digest[:12]}.json"
    (raw_dir / filename).write_bytes(content)
    manifest_path = tmp_path / "repository-metadata-manifest.json"
    manifest = {
        "entries": [
            {
                "project_id": "project-a",
                "url": "https://pypi.org/pypi/project/json",
                "http_status": 200,
                "sha256": digest,
                "path": filename,
            }
        ]
    }
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    config = SimpleNamespace(
        sample=[
            SimpleNamespace(
                project_id="project-a",
                package_purl="pkg:pypi/project",
                repository_url="https://github.com/example/project",
            )
        ]
    )

    def fail_http_client():
        raise AssertionError("Offline preparation must not construct an HTTP client")

    monkeypatch.setattr("scripts.prepare_manual_validation.HttpClient", fail_http_client)
    rows, manifest = prepare_repository_rows(config, raw_dir, offline=True)
    assert rows[0]["automatic_assessment"] == "match"
    assert rows[0]["raw_object_sha256"] == digest
    assert manifest["entries"][0]["http_status"] == 200
    manifest["entries"][0]["sha256"] = "0" * 64
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match="hash mismatch"):
        prepare_repository_rows(config, raw_dir, offline=True)
