from __future__ import annotations

import csv
from pathlib import Path

import pytest
from textual.widgets import Input, Select, TextArea

from observatory.collectors.http import HttpClient
from observatory.review.app import ReviewApp
from observatory.review.workbooks import (
    WORKBOOKS,
    best_evidence_url,
    evidence_candidates,
    is_pending,
    read_workbook,
)

pytestmark = pytest.mark.anyio

FIELDS = [
    "review_id",
    "project_id",
    "vulnerability_id",
    "classification",
    "fixed_version",
    "fixed_release_at",
    "signed_delta_seconds",
    "affected_ranges",
    "fixed_versions",
    "evidence_urls",
    "mapping_method",
    "reviewer_id",
    "reviewer_type",
    "label",
    "error_type",
    "evidence_url",
    "notes",
    "validated_at",
]


def make_workbook(tmp_path: Path) -> Path:
    path = tmp_path / "fix-mapping-review.csv"
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        for index, label in ((1, ""), (2, "correct")):
            writer.writerow(
                {
                    "review_id": f"fix:{index}",
                    "project_id": "demo",
                    "vulnerability_id": f"CVE-2024-000{index}",
                    "classification": "fix_before_publication",
                    "fixed_version": "1.0.1",
                    "fixed_release_at": "2024-06-01T10:00:00",
                    "signed_delta_seconds": "-7200",
                    "affected_ranges": "GHSA:< 1.0.1..1.0.1",
                    "fixed_versions": "1.0.1",
                    "evidence_urls": "https://example.org/evidence",
                    "mapping_method": "synthetic",
                    "reviewer_type": "agent" if label else "",
                    "label": label,
                }
            )
    return path


async def test_review_workbench_saves_only_current_row_without_network(tmp_path, monkeypatch):
    path = make_workbook(tmp_path)

    def fail_network(*args, **kwargs):
        raise AssertionError("Review workbench attempted a network request")

    monkeypatch.setattr(HttpClient, "get", fail_network)
    spec, resolved = WORKBOOKS["fix-mapping"], path
    app = ReviewApp(spec, resolved, "reviewer-01")
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        app.query_one("#label", Select).value = "correct"
        app.query_one("#evidence-url", Input).value = "https://example.org/reviewed"
        app.query_one("#notes", TextArea).text = "Checked the fixed release and timestamp."
        await pilot.press("ctrl+s")
        await pilot.pause()

    fields, rows = read_workbook(path)
    assert fields == FIELDS
    first, second = rows
    assert first["label"] == "correct"
    assert first["reviewer_id"] == "reviewer-01"
    assert first["reviewer_type"] == "human"
    assert first["evidence_url"] == "https://example.org/reviewed"
    assert first["notes"] == "Checked the fixed release and timestamp."
    assert first["validated_at"]
    assert second["label"] == "correct"
    assert second["reviewer_type"] == "agent"
    assert second["validated_at"] == ""


async def test_review_workbench_rejects_missing_required_fields(tmp_path):
    path = make_workbook(tmp_path)
    app = ReviewApp(WORKBOOKS["fix-mapping"], path, "reviewer-01")
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        app.query_one("#label", Select).value = "correct"
        app.query_one("#evidence-url", Input).value = "https://example.org/reviewed"
        app.query_one("#notes", TextArea).text = ""
        await pilot.press("ctrl+s")
        await pilot.pause()

    _, rows = read_workbook(path)
    assert rows[0]["label"] == ""
    assert rows[0]["reviewer_type"] == ""
    assert rows[0]["validated_at"] == ""


def test_preliminary_agent_decisions_remain_pending_for_human_review():
    assert is_pending({"label": "correct", "reviewer_type": "agent"}) is True
    assert is_pending({"label": "correct", "reviewer_type": "human"}) is False
    assert is_pending({"label": "incorrect", "reviewer_type": ""}) is True
    assert is_pending({"label": "uncertain", "reviewer_type": "human"}) is True


def test_evidence_links_prefer_human_advisory_and_specific_upstream_pages():
    api_row = {
        "evidence_urls": ";".join(
            [
                "https://api.deps.dev/v3/systems/pypi/packages/demo/versions/1.0.1",
                "https://api.osv.dev/v1/vulns/GHSA-abcd-1234-efgh",
                "https://api.github.com/advisories?ecosystem=pip&affects=demo",
            ]
        )
    }
    assert best_evidence_url(api_row, WORKBOOKS["fix-mapping"]) == (
        "https://github.com/advisories/GHSA-abcd-1234-efgh"
    )
    assert set(evidence_candidates(api_row, WORKBOOKS["fix-mapping"])[-2:]) == {
        "https://api.github.com/advisories?ecosystem=pip&affects=demo",
        "https://api.osv.dev/v1/vulns/GHSA-abcd-1234-efgh",
    }

    upstream_row = {
        "candidate_upstream_urls": ";".join(
            [
                "https://github.com/example/project",
                "https://api.osv.dev/v1/vulns/GHSA-abcd-1234-efgh",
                "https://github.com/example/project/releases/tag/1.0.1",
            ]
        )
    }
    assert best_evidence_url(upstream_row, WORKBOOKS["fix-omission"]) == (
        "https://github.com/example/project/releases/tag/1.0.1"
    )
