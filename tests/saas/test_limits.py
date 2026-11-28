from __future__ import annotations

from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy.orm import Session
from tests.saas.conftest import auth
from tests.saas.test_workflow import create_analysis, create_project

from observatory.saas.fixtures import sample_manifest


def usage(client, tenant: str) -> dict:
    response = client.get("/api/v1/me", headers=auth(tenant))
    assert response.status_code == 200
    return response.json()


def test_plan_limit_preserves_counts_and_higher_plan_succeeds(client):
    project_a = create_project(client, "tenant-a", "A limited")
    project_b = create_project(client, "tenant-b", "B team")
    first_a = create_analysis(client, "tenant-a", project_a)
    second_a = create_analysis(client, "tenant-a", project_a)
    third_a = create_analysis(client, "tenant-a", project_a)
    assert first_a.status_code == 201
    assert second_a.status_code == 201
    assert third_a.status_code == 429
    assert third_a.json()["detail"] == {
        "code": "plan_limit_exceeded",
        "plan": "community",
        "limit": 2,
        "used": 2,
    }
    assert len(client.get("/api/v1/analyses", headers=auth("tenant-a")).json()) == 2
    assert usage(client, "tenant-a")["analyses_used"] == 2
    assert usage(client, "tenant-a")["analyses_remaining"] == 0

    for expected_count in range(1, 4):
        response = create_analysis(client, "tenant-b", project_b)
        assert response.status_code == 201
        analyses = client.get("/api/v1/analyses", headers=auth("tenant-b")).json()
        assert len(analyses) == expected_count
    assert usage(client, "tenant-b")["analyses_used"] == 3
    assert usage(client, "tenant-b")["analyses_remaining"] == 2


def test_invalid_manifest_does_not_consume_allowance(client):
    project_id = create_project(client, "tenant-a", "Invalid")
    manifest = sample_manifest()
    manifest["edges"] = [{"from_node": 0, "to_node": 99}]
    response = create_analysis(client, "tenant-a", project_id, manifest)
    assert response.status_code == 422
    assert client.get("/api/v1/analyses", headers=auth("tenant-a")).json() == []
    assert usage(client, "tenant-a")["analyses_used"] == 0


def test_failed_analysis_commit_rolls_back_allowance(client, monkeypatch):
    project_id = create_project(client, "tenant-a", "Rollback")
    with monkeypatch.context() as patch:

        def fail_commit(_):
            raise RuntimeError("Injected commit failure")

        patch.setattr(Session, "commit", fail_commit)
        with pytest.raises(RuntimeError, match="Injected commit failure"):
            create_analysis(client, "tenant-a", project_id)
    assert client.get("/api/v1/analyses", headers=auth("tenant-a")).json() == []
    assert usage(client, "tenant-a")["analyses_used"] == 0


def test_concurrent_requests_cannot_exceed_allowance(client):
    project_id = create_project(client, "tenant-a", "Concurrent")
    with ThreadPoolExecutor(max_workers=6) as executor:
        responses = list(
            executor.map(
                lambda _: create_analysis(client, "tenant-a", project_id),
                range(6),
            )
        )
    counts = Counter(response.status_code for response in responses)
    assert counts == {201: 2, 429: 4}
    assert len(client.get("/api/v1/analyses", headers=auth("tenant-a")).json()) == 2
    assert usage(client, "tenant-a")["analyses_used"] == 2
