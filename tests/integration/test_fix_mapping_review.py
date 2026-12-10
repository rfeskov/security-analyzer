from __future__ import annotations

import csv
import hashlib
import json
from datetime import timedelta

from scripts.prepare_manual_validation import main as prepare_validation
from scripts.review_fix_mappings import evaluate_observation, should_review
from scripts.score_manual_validation import main as score_validation
from tests.conftest import advisory, loaded_seeded_config

from observatory.build import build_study
from observatory.storage.database import session_scope
from observatory.storage.models import FixObservation
from observatory.storage.raw import RawStore


def test_consistency_review_distinguishes_fixed_unknown_and_unfixed(tmp_path):
    config, _ = loaded_seeded_config(tmp_path)
    build_study(config)
    with session_scope(config.database, read_only=True) as session:
        observations = {row.vulnerability_id: row for row in session.query(FixObservation).all()}
        assert evaluate_observation(session, observations["CVE-2024-0001"])["label"] == "correct"
        assert evaluate_observation(session, observations["CVE-2024-0002"])["label"] == "correct"
        assert evaluate_observation(session, observations["CVE-2024-0003"])["label"] == "uncertain"
        assert evaluate_observation(session, observations["CVE-2024-0004"])["label"] == "correct"


def test_consistency_review_detects_timestamp_mismatch(tmp_path):
    config, _ = loaded_seeded_config(tmp_path)
    build_study(config)
    with session_scope(config.database) as session:
        observation = (
            session.query(FixObservation)
            .filter(FixObservation.vulnerability_id == "CVE-2024-0002")
            .one()
        )
        observation.fixed_release_at += timedelta(seconds=1)
        result = evaluate_observation(session, observation)
        assert result["label"] == "incorrect"
        assert result["error_type"] == "incorrect_release_timestamp"


def test_existing_labels_are_not_recomputed_by_default():
    assert should_review({"label": "correct"}, False) is False
    assert should_review({"label": "uncertain"}, False) is False
    assert should_review({"label": "correct"}, True) is True
    assert should_review({"label": ""}, False) is True


def label_human_review(path, upstream=False):
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        fields = reader.fieldnames
        rows = list(reader)
    assert fields is not None
    for row in rows:
        row.update(
            {
                "reviewer_id": "synthetic-human",
                "reviewer_type": "human",
                "label": "correct",
                "evidence_url": "https://example.invalid/review-evidence",
                "notes": "Synthetic review fixture; not real pilot evidence.",
                "validated_at": "2026-12-07T00:00:00+00:00",
            }
        )
        if upstream:
            row["upstream_fixed_versions"] = row["collected_fixed_versions"]
            row["upstream_search_scope"] = "All synthetic upstream releases through cutoff"
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def test_offline_validation_preparation_and_scoring_end_to_end(tmp_path):
    config, config_path = loaded_seeded_config(tmp_path)
    identifiers = [
        ("GHSA-PRE-0001", "CVE-2024-0001", "1.0.1"),
        ("GHSA-POST-0002", "CVE-2024-0002", "1.0.2"),
        ("GHSA-UNFIX-0003", "CVE-2024-0003", None),
        ("GHSA-TIME-0004", "CVE-2024-0004", "1.0.3"),
    ]
    advisories = [advisory(*identifier) for identifier in identifiers]
    advisories[0]["references"] = [
        "https://example.invalid/demo/security/advisories/GHSA-PRE-0001",
        "https://github.com/advisories/GHSA-PRE-0001",
        "https://nvd.nist.gov/vuln/detail/CVE-2024-0001",
    ]
    store = RawStore.start(config.raw_dir, config.fingerprint, resume=True)
    store.put_json(
        record_type="ghsa_page",
        project_id="demo",
        source_id="page-1",
        source_url="https://api.github.com/advisories?affects=demo",
        value=advisories,
        http_status=200,
    )
    frame = {
        "entries": [
            {
                "package_purl": "pkg:pypi/Demo",
                "repository_url": "https://example.invalid/demo",
                "advisory_ids": [identifier[0] for identifier in identifiers],
            }
        ]
    }
    config.processed_dir.mkdir(parents=True, exist_ok=True)
    (config.processed_dir / "pilot-sampling-frame.json").write_text(
        json.dumps(frame), encoding="utf-8"
    )
    build_study(config)

    output = config.root / config.data.storage.validation_dir
    registry_raw = output / "raw"
    registry_raw.mkdir(parents=True)
    content = json.dumps(
        {"info": {"project_urls": {"Source": "https://github.com/example/demo"}}}
    ).encode()
    digest = hashlib.sha256(content).hexdigest()
    filename = f"demo-{digest[:12]}.json"
    (registry_raw / filename).write_bytes(content)
    (output / "repository-metadata-manifest.json").write_text(
        json.dumps(
            {
                "entries": [
                    {
                        "project_id": "demo",
                        "url": "https://pypi.org/pypi/demo/json",
                        "http_status": 200,
                        "sha256": digest,
                        "path": filename,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    assert prepare_validation(["--config", str(config_path), "--offline"]) == 0
    upstream_path = output / "fix-omission-review.csv"
    with upstream_path.open(newline="", encoding="utf-8") as handle:
        upstream_rows = list(csv.DictReader(handle))
    assert len(upstream_rows) == 4
    candidates = upstream_rows[0]["candidate_upstream_urls"]
    assert "https://example.invalid/demo/security/advisories/GHSA-PRE-0001" in candidates
    assert "https://github.com/advisories/GHSA-PRE-0001" not in candidates
    assert "nvd.nist.gov" not in candidates
    assert score_validation(["--directory", str(output)]) == 0
    initial_report = json.loads((output / "quality-report.json").read_text())
    assert initial_report["upstream_fix_omission"]["eligible"] == 4
    assert initial_report["ready_for_completion"] is False

    label_human_review(output / "repository-review.csv")
    label_human_review(output / "fix-mapping-review.csv")
    label_human_review(upstream_path, upstream=True)
    (output / "review-metadata.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "independent_reviewers": [
                    {
                        "reviewer_id": "synthetic-human",
                        "independent_from_implementation": True,
                    }
                ],
                "adjudication_procedure": "Synthetic fixture procedure",
                "disagreements": [],
                "adjudication_complete": True,
            }
        ),
        encoding="utf-8",
    )
    assert prepare_validation(["--config", str(config_path), "--offline"]) == 0
    with upstream_path.open(newline="", encoding="utf-8") as handle:
        regenerated = list(csv.DictReader(handle))
    assert all(row["label"] == "correct" for row in regenerated)
    assert all(row["upstream_search_scope"] for row in regenerated)
    assert score_validation(["--directory", str(output)]) == 0
    final_report = json.loads((output / "quality-report.json").read_text())
    assert final_report["upstream_fix_omission"]["true_positive_versions"] == 3
    assert final_report["upstream_fix_omission"]["false_negative_versions"] == 0
    assert final_report["upstream_fix_omission"]["recall"] == 1
    assert final_report["fix_mapping"]["recall"] == 1
    assert final_report["advisory_enumeration"]["recall"] == 1
    assert final_report["ready_for_completion"] is True
