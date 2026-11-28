from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from scripts.check_progress import RoadmapError, render_report, validate_roadmap


def document(evidence: list[str] | None = None) -> dict:
    return {
        "version": 1,
        "project": "test",
        "next_milestone": "next",
        "milestones": [
            {
                "id": "base",
                "title": "Base",
                "status": "done",
                "depends_on": [],
                "evidence": evidence if evidence is not None else ["artifact.txt"],
                "runtime_evidence": [],
            },
            {
                "id": "next",
                "title": "Next",
                "status": "pending",
                "depends_on": ["base"],
                "evidence": [],
                "runtime_evidence": [],
            },
        ],
    }


def test_actual_roadmap_is_valid():
    root = Path(__file__).parents[2]
    data = yaml.safe_load((root / "roadmap.yaml").read_text())
    milestones = validate_roadmap(data, root)
    report = render_report(data, milestones, root)
    assert "django_vertical_slice" in report
    assert "interface_read_model" in report
    assert "release_engineering" in report
    assert "production verification" in report


def test_done_milestone_requires_existing_evidence(tmp_path):
    with pytest.raises(RoadmapError, match="Missing evidence"):
        validate_roadmap(document(), tmp_path)


def test_dependency_must_be_done_before_active_milestone(tmp_path):
    (tmp_path / "artifact.txt").write_text("ok")
    data = document()
    data["milestones"][0]["status"] = "pending"
    data["milestones"][0]["evidence"] = []
    data["milestones"][1]["status"] = "in_progress"
    with pytest.raises(RoadmapError, match="unfinished milestone"):
        validate_roadmap(data, tmp_path)


def test_multiple_active_milestones_are_rejected(tmp_path):
    (tmp_path / "artifact.txt").write_text("ok")
    data = document()
    data["milestones"][0]["status"] = "in_progress"
    data["milestones"][1]["status"] = "in_progress"
    with pytest.raises(RoadmapError, match="Only one in_progress"):
        validate_roadmap(data, tmp_path)


def test_runtime_evidence_does_not_fail_clean_checkout(tmp_path):
    (tmp_path / "artifact.txt").write_text("ok")
    data = document()
    data["milestones"][0]["runtime_evidence"] = ["data/generated.json"]
    milestones = validate_roadmap(data, tmp_path)
    assert "runtime evidence 0/1" in render_report(data, milestones, tmp_path)


def test_completed_roadmap_allows_null_next(tmp_path):
    (tmp_path / "artifact.txt").write_text("ok")
    data = document()
    data["next_milestone"] = None
    data["milestones"][1]["status"] = "done"
    data["milestones"][1]["evidence"] = ["artifact.txt"]
    milestones = validate_roadmap(data, tmp_path)
    report = render_report(data, milestones, tmp_path)
    assert "2/2 milestones done (100%)" in report
    assert "Next: none — all milestones complete" in report


def test_null_next_requires_all_milestones_done(tmp_path):
    (tmp_path / "artifact.txt").write_text("ok")
    data = document()
    data["next_milestone"] = None
    with pytest.raises(RoadmapError, match="only when all milestones are done"):
        validate_roadmap(data, tmp_path)


def test_dependency_cycle_is_rejected(tmp_path):
    data = document()
    data["milestones"][0]["depends_on"] = ["next"]
    data["milestones"][0]["status"] = "pending"
    data["milestones"][0]["evidence"] = []
    with pytest.raises(RoadmapError, match="Dependency cycle"):
        validate_roadmap(data, tmp_path)


def production_document() -> dict:
    data = document()
    data["milestones"][0]["production_gate"] = True
    data["milestones"][0]["verification"] = {
        "required": ["security_review", "verified_at"],
        "records": {},
    }
    return data


def test_done_production_gate_requires_verification_records(tmp_path):
    (tmp_path / "artifact.txt").write_text("ok")
    with pytest.raises(RoadmapError, match="missing verification"):
        validate_roadmap(production_document(), tmp_path)


def test_complete_production_gate_verification_is_reported(tmp_path):
    (tmp_path / "artifact.txt").write_text("ok")
    data = production_document()
    data["milestones"][0]["verification"]["records"] = {
        "security_review": "docs/security-review.md",
        "verified_at": "2026-11-25T00:00:00Z",
    }
    milestones = validate_roadmap(data, tmp_path)
    report = render_report(data, milestones, tmp_path)
    assert "production verification 2/2" in report


def test_pending_production_gate_can_have_empty_verification(tmp_path):
    data = production_document()
    data["milestones"][0]["status"] = "pending"
    data["milestones"][0]["evidence"] = []
    milestones = validate_roadmap(data, tmp_path)
    assert milestones[0].production_gate is True
    assert milestones[0].verification_records == {}
