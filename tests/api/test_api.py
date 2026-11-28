from __future__ import annotations

import csv
import io
import json

import pytest
from fastapi.testclient import TestClient
from tests.conftest import loaded_seeded_config

from observatory.api.app import create_app
from observatory.build import build_study
from observatory.reports import generate_report


@pytest.fixture()
def api(tmp_path):
    config, _ = loaded_seeded_config(tmp_path)
    build_study(config)
    client = TestClient(create_app(config))
    return client, config


def test_health_and_openapi(api):
    client, _ = api
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    schema = client.get("/api/v1/openapi.json")
    assert schema.status_code == 200
    assert "/api/v1/snapshots/{run_id}/projects" in schema.json()["paths"]
    assert "Authorization" not in schema.text
    docs = client.get("/api/docs")
    assert docs.status_code == 200
    assert "cdn.jsdelivr.net" in docs.headers["content-security-policy"]
    assert health.headers["x-content-type-options"] == "nosniff"


def test_snapshot_and_manifest(api):
    client, config = api
    snapshots = client.get("/api/v1/snapshots")
    assert snapshots.status_code == 200
    assert len(snapshots.json()) == 1
    run_id = snapshots.json()[0]["run_id"]
    latest = client.get("/api/v1/snapshots/latest")
    assert latest.json()["run_id"] == run_id
    assert latest.json()["is_latest"] is True
    manifest = client.get(f"/api/v1/snapshots/{run_id}/manifest")
    assert manifest.status_code == 200
    assert manifest.json()["collection_run_id"] == run_id
    assert manifest.json()["observation_count"] == 4
    assert client.get("/api/v1/snapshots/not-a-snapshot").status_code == 404


def test_projects_filters_and_pagination(api):
    client, _ = api
    response = client.get("/api/v1/snapshots/latest/projects?limit=1&offset=0")
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert len(body["items"]) == 1
    project = body["items"][0]
    assert project["project_id"] == "demo"
    assert project["coverage"]["vulnerabilities"] == 4
    assert project["coverage"]["right_censored"] == 1
    assert project["latest_hhi"] == 0.375
    assert client.get("/api/v1/snapshots/latest/projects?search=django").json()["total"] == 0
    filtered = client.get("/api/v1/snapshots/latest/projects?classification=fix_before_publication")
    assert filtered.json()["total"] == 1
    assert client.get("/api/v1/snapshots/latest/projects?limit=0").status_code == 422
    assert client.get("/api/v1/snapshots/latest/projects?offset=-1").status_code == 422


def test_project_and_vulnerability_details(api):
    client, _ = api
    project = client.get("/api/v1/snapshots/latest/projects/demo")
    assert project.status_code == 200
    assert len(project.json()["vulnerabilities"]) == 4
    vulnerabilities = client.get(
        "/api/v1/snapshots/latest/projects/demo/vulnerabilities?limit=2&offset=0"
    )
    assert vulnerabilities.json()["total"] == 4
    assert len(vulnerabilities.json()["items"]) == 2
    detail = client.get("/api/v1/snapshots/latest/vulnerabilities/CVE-2024-0001")
    assert detail.status_code == 200
    body = detail.json()
    assert body["fix_observation"]["fixed_version"] == "1.0.1"
    assert body["fix_observation"]["signed_release_delta_seconds"] == -7200
    assert body["fix_observation"]["display_status"] == ("Исправление было доступно до публикации")
    assert "2 ч" in body["fix_observation"]["display_delta"]
    assert body["maintenance_window"]["hhi"] == 0.375
    assert len(body["affected_ranges"]) == 2
    assert len(body["evidence"]) >= 3
    assert "GHSA-ALIAS-0005" in body["aliases"]
    assert "alice@example.com" not in json.dumps(body)


def test_censored_and_unknown_release_views(api):
    client, _ = api
    censored = client.get("/api/v1/snapshots/latest/vulnerabilities/CVE-2024-0003").json()
    assert censored["fix_observation"]["censored"] is True
    assert censored["fix_observation"]["censoring_date"] is not None
    assert censored["maintenance_window"] is not None
    unknown = client.get("/api/v1/snapshots/latest/vulnerabilities/CVE-2024-0004").json()
    assert unknown["fix_observation"]["classification"] == "fixed_release_time_unknown"
    assert unknown["fix_observation"]["display_delta"] == "Недостаточно данных"


def test_validation_exclusions_and_errors(api):
    client, _ = api
    validation = client.get("/api/v1/snapshots/latest/validation")
    assert validation.status_code == 200
    assert validation.json()["status"] == "passed_with_warnings"
    assert validation.json()["error_count"] == 0
    exclusions = client.get("/api/v1/snapshots/latest/exclusions")
    assert exclusions.status_code == 200
    assert exclusions.json()["total"] == 0
    missing = client.get("/api/v1/snapshots/latest/vulnerabilities/CVE-0000-0000")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "not_found"


def test_exports_match_existing_report(api):
    client, config = api
    exported = client.get("/api/v1/snapshots/latest/exports/profile.json")
    assert exported.status_code == 200
    report_path = generate_report(config).path
    assert exported.json() == json.loads(report_path.read_text())
    response = client.get("/api/v1/snapshots/latest/exports/observations.csv")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    rows = list(csv.DictReader(io.StringIO(response.text)))
    assert len(rows) == 4
    assert rows[0]["project_id"] == "demo"
    assert "alice@example.com" not in response.text


def test_read_requests_do_not_modify_database(api):
    client, config = api
    before = config.database.stat().st_mtime_ns
    assert client.get("/api/v1/snapshots/latest/projects").status_code == 200
    assert client.get("/api/v1/snapshots/latest/projects/demo").status_code == 200
    assert client.get("/api/v1/snapshots/latest/validation").status_code == 200
    assert client.get("/api/v1/snapshots/latest/exports/observations.csv").status_code == 200
    assert config.database.stat().st_mtime_ns == before
