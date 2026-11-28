from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from tests.conftest import loaded_seeded_config

from observatory.api.app import create_app
from observatory.build import build_study


@pytest.fixture()
def web(tmp_path):
    config, _ = loaded_seeded_config(tmp_path)
    build_study(config)
    return TestClient(create_app(config))


def test_overview_has_readable_metrics_chart_and_local_assets(web):
    response = web.get("/")
    assert response.status_code == 200
    assert "Безопасность и сопровождение OSS" in response.text
    assert "До публикации" in response.text
    assert "После публикации" in response.text
    assert "data-chart=" in response.text
    assert "/static/vendor/htmx.min.js" in response.text
    assert "/static/vendor/plotly-basic.min.js" in response.text
    assert "script-src 'self'" in response.headers["content-security-policy"]
    assert "https://cdn.jsdelivr.net" not in response.headers["content-security-policy"]


def test_projects_filters_and_htmx_partial(web):
    response = web.get("/snapshots/latest/projects?search=no-such-project")
    assert response.status_code == 200
    assert "Проекты не найдены" in response.text
    partial = web.get(
        "/snapshots/latest/projects?classification=fix_before_publication",
        headers={"HX-Request": "true"},
    )
    assert partial.status_code == 200
    assert "demo" in partial.text
    assert "<html" not in partial.text
    full = web.get("/snapshots/latest/projects?classification=fix_before_publication")
    assert full.text.count('name="classification"') == 1
    assert "fix_before_publication" in full.text


def test_project_and_vulnerability_pages_are_complete(web):
    project = web.get("/snapshots/latest/projects/demo")
    assert project.status_code == 200
    assert "Требуется проверка связи" in project.text
    assert "CVE-2024-0001" in project.text
    assert "Timeline и evidence" in project.text
    vulnerability = web.get("/snapshots/latest/vulnerabilities/CVE-2024-0001")
    assert vulnerability.status_code == 200
    assert "Исправление было доступно до публикации" in vulnerability.text
    assert "За 2 ч до публикации GHSA" in vulnerability.text
    assert "0.375" in vulnerability.text
    assert "GHSA-ALIAS-0005" in vulnerability.text
    assert "UNVERIFIED" not in vulnerability.text or "unvalidated" in vulnerability.text
    assert "alice@example.com" not in vulnerability.text


def test_snapshot_validation_and_downloads(web):
    response = web.get("/snapshots/latest/validation")
    assert response.status_code == 200
    assert "passed_with_warnings" in response.text
    assert "fix_observations.parquet" in response.text
    assert "make reproduce" in response.text
    parquet = web.get("/api/v1/snapshots/latest/exports/fix_observations.parquet")
    assert parquet.status_code == 200
    assert parquet.content.startswith(b"PAR1")
    missing = web.get("/api/v1/snapshots/latest/exports/not-an-artifact.parquet")
    assert missing.status_code == 404


def test_html_404_uses_readable_error_page(web):
    response = web.get("/snapshots/latest/projects/not-a-project")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("text/html")
    assert "Ресурс не найден" in response.text
    assert "Вернуться к обзору" in response.text
