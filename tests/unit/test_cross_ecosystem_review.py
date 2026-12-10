from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

import pytest
from scripts.prepare_cross_ecosystem_review import main, score_directory


def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


def read_csv(path: Path):
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        return list(reader), reader.fieldnames


def write_csv(path: Path, rows, fields) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def fixture(tmp_path: Path):
    raw_dir = tmp_path / "sampling"
    advisory = {
        "ghsa_id": "GHSA-45x7-px36-x8w8",
        "references": [
            "https://github.com/paramiko/paramiko/issues/2337",
            "https://github.com/advisories/GHSA-45x7-px36-x8w8",
            "https://nvd.nist.gov/vuln/detail/CVE-2023-48795",
        ],
    }
    content = json.dumps([advisory]).encode()
    digest = hashlib.sha256(content).hexdigest()
    page = raw_dir / "page-0001-test.json"
    page.parent.mkdir(parents=True)
    page.write_bytes(content)
    write_json(
        raw_dir / "manifest.json",
        {"pages": [{"path": page.name, "sha256": digest}]},
    )
    report_path = tmp_path / "report.json"
    write_json(
        report_path,
        {
            "entries": [
                {
                    "research_eligible": True,
                    "automatic_assessment": "registry_disagreement",
                    "advisory_id": "GHSA-45x7-px36-x8w8",
                    "cve_id": "CVE-2023-48795",
                    "summary": "Terrapin",
                    "package_purl": "pkg:pypi/paramiko",
                    "affected_packages": [
                        {"ecosystem": "rust", "name": "russh"},
                        {"ecosystem": "pip", "name": "paramiko"},
                    ],
                    "affected_ranges": [
                        {
                            "vulnerable_version_range": ">= 2.5.0, < 3.4.0",
                            "fixed_version": "3.4.0",
                        }
                    ],
                    "ghsa_candidate_repository_url": "https://github.com/warp-tech/russh",
                    "registry_repository_urls": ["https://github.com/paramiko/paramiko"],
                    "resolved_repository_url": None,
                    "mapping_status": "registry_disagreement",
                    "notes": "Conflict",
                }
            ]
        },
    )
    metadata_content = json.dumps(
        {
            "info": {
                "home_page": "https://www.paramiko.org",
                "project_urls": {"Source": "https://github.com/paramiko/paramiko"},
            }
        }
    ).encode()
    metadata_digest = hashlib.sha256(metadata_content).hexdigest()
    registry_dir = tmp_path / "registry"
    registry_dir.mkdir()
    metadata_path = registry_dir / "paramiko.json"
    metadata_path.write_bytes(metadata_content)
    registry_manifest = registry_dir / "manifest.json"
    write_json(
        registry_manifest,
        {
            "entries": [
                {
                    "package_purl": "pkg:pypi/paramiko",
                    "url": "https://pypi.org/pypi/paramiko/json",
                    "http_status": 200,
                    "sha256": metadata_digest,
                    "path": metadata_path.name,
                }
            ]
        },
    )
    return report_path, raw_dir, registry_manifest, tmp_path / "validation"


def test_cross_review_preserves_human_answers_and_checks_consistency(tmp_path):
    report_path, raw_dir, registry_manifest, directory = fixture(tmp_path)
    arguments = [
        "--report",
        str(report_path),
        "--raw-dir",
        str(raw_dir),
        "--registry-manifest",
        str(registry_manifest),
        "--directory",
        str(directory),
    ]
    assert main(arguments) == 0
    path = directory / "cross-ecosystem-review.csv"
    rows, fields = read_csv(path)
    assert len(rows) == 1
    assert "https://github.com/paramiko/paramiko/issues/2337" in rows[0]["candidate_upstream_urls"]
    assert "nvd.nist.gov" not in rows[0]["candidate_upstream_urls"]
    assert (
        "https://github.com/advisories/GHSA-45x7-px36-x8w8"
        not in rows[0]["candidate_upstream_urls"]
    )
    rows[0].update(
        {
            "confirmed_repository_url": "https://github.com/paramiko/paramiko",
            "reviewer_id": "reviewer-01",
            "reviewer_type": "human",
            "label": "incorrect",
            "error_type": "incorrect_repository_mapping",
            "evidence_url": "https://github.com/paramiko/paramiko/issues/2337",
            "notes": "GHSA candidate is russh, not the Python Paramiko repository.",
            "validated_at": "2026-12-08T00:00:00+00:00",
        }
    )
    write_csv(path, rows, fields)
    (directory / "review-metadata.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "independent_reviewers": [
                    {"reviewer_id": "reviewer-01", "independent_from_implementation": True}
                ],
                "adjudication_procedure": "Independent reviewer resolves repository conflicts.",
                "disagreements": [],
                "adjudication_complete": True,
            }
        ),
        encoding="utf-8",
    )
    assert main(arguments) == 0
    rows, _ = read_csv(path)
    assert rows[0]["confirmed_repository_url"] == "https://github.com/paramiko/paramiko"
    assert rows[0]["label"] == "incorrect"
    report = json.loads((directory / "cross-ecosystem-quality.json").read_text())
    assert report["ready_for_completion"] is True
    assert report["repository_mapping"]["incorrect"] == 1

    rows[0]["label"] = "correct"
    write_csv(path, rows, fields)
    with pytest.raises(ValueError, match="Inconsistent cross-ecosystem review labels"):
        score_directory(directory)


def test_cross_review_uncertain_row_supports_only_limited_readiness(tmp_path):
    report_path, raw_dir, registry_manifest, directory = fixture(tmp_path)
    arguments = [
        "--report",
        str(report_path),
        "--raw-dir",
        str(raw_dir),
        "--registry-manifest",
        str(registry_manifest),
        "--directory",
        str(directory),
    ]
    assert main(arguments) == 0
    path = directory / "cross-ecosystem-review.csv"
    rows, fields = read_csv(path)
    rows[0].update(
        {
            "label": "uncertain",
            "reviewer_id": "reviewer-01",
            "reviewer_type": "human",
            "evidence_url": "https://example.org/evidence",
            "notes": "Upstream ownership remains unresolved.",
            "validated_at": "2026-12-08T00:00:00+00:00",
        }
    )
    write_csv(path, rows, fields)
    (directory / "review-metadata.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "independent_reviewers": [
                    {"reviewer_id": "reviewer-01", "independent_from_implementation": True}
                ],
                "adjudication_procedure": "Independent reviewer resolves repository conflicts.",
                "disagreements": [],
                "adjudication_complete": True,
            }
        ),
        encoding="utf-8",
    )
    assert main(arguments + ["--score-only"]) == 0
    report = json.loads((directory / "cross-ecosystem-quality.json").read_text())
    assert report["ready_for_completion"] is False
    assert report["ready_with_limitations"] is True
    assert report["status"] == "ready_with_limitations"
    assert report["limitations"]["uncertain_rows"] == [
        "cross-repository:GHSA-45x7-px36-x8w8:pkg:pypi/paramiko"
    ]
