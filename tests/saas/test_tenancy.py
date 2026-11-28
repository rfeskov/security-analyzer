from __future__ import annotations

from sqlalchemy import inspect, select
from tests.saas.conftest import auth

from observatory.saas.database import (
    create_saas_engine,
    create_saas_session_factory,
    initialize_saas,
)
from observatory.saas.models import SaaSAPIToken, SaaSTenantUsage


def test_health_authentication_and_plan_identity(client):
    assert client.get("/health").status_code == 200
    assert client.get("/api/v1/me").status_code == 401
    assert client.get("/api/v1/me", headers={"Authorization": "Bearer wrong"}).status_code == 401

    tenant_a = client.get("/api/v1/me", headers=auth("tenant-a"))
    tenant_b = client.get("/api/v1/me", headers=auth("tenant-b"))
    assert tenant_a.status_code == 200
    assert tenant_a.json() == {
        "tenant_id": "tenant-a",
        "organization": "Northwind Retail",
        "plan": "community",
        "analysis_limit": 2,
        "analyses_used": 0,
        "analyses_remaining": 2,
    }
    assert tenant_b.json()["plan"] == "team"
    assert tenant_b.json()["analysis_limit"] == 5


def test_project_operations_are_tenant_scoped(client):
    project_a = client.post(
        "/api/v1/projects",
        headers=auth("tenant-a"),
        json={"name": "A shop"},
    )
    project_b = client.post(
        "/api/v1/projects",
        headers=auth("tenant-b"),
        json={"name": "B consulting app"},
    )
    assert project_a.status_code == 201
    assert project_b.status_code == 201
    a_id = project_a.json()["id"]
    b_id = project_b.json()["id"]
    assert "tenant_id" not in project_a.json()

    assert [
        item["id"] for item in client.get("/api/v1/projects", headers=auth("tenant-a")).json()
    ] == [a_id]
    assert [
        item["id"] for item in client.get("/api/v1/projects", headers=auth("tenant-b")).json()
    ] == [b_id]
    assert client.get(f"/api/v1/projects/{b_id}", headers=auth("tenant-a")).status_code == 404
    intact = client.get(f"/api/v1/projects/{b_id}", headers=auth("tenant-b"))
    assert intact.status_code == 200
    assert intact.json() == project_b.json()


def test_client_cannot_assign_tenant_or_submit_blank_project(client):
    wrong_tenant = client.post(
        "/api/v1/projects",
        headers=auth("tenant-a"),
        json={"name": "Injected", "tenant_id": "tenant-b"},
    )
    blank = client.post("/api/v1/projects", headers=auth("tenant-a"), json={"name": "  "})
    assert wrong_tenant.status_code == 422
    assert blank.status_code == 422
    assert client.get("/api/v1/projects", headers=auth("tenant-a")).json() == []


def test_migration_seed_hashes_and_idempotent_usage(tmp_path):
    path = tmp_path / "saas.sqlite"
    initialize_saas(path)
    engine = create_saas_engine(path)
    expected_tables = {
        "saas_plans",
        "saas_tenants",
        "saas_api_tokens",
        "saas_projects",
        "saas_analyses",
        "saas_tenant_usage",
    }
    assert expected_tables <= set(inspect(engine).get_table_names())
    factory = create_saas_session_factory(engine)
    with factory() as session:
        hashes = session.scalars(select(SaaSAPIToken.token_hash)).all()
        assert len(hashes) == 2
        assert all(len(value) == 64 for value in hashes)
        assert all("test-token" not in value for value in hashes)
        usage = session.get(SaaSTenantUsage, "tenant-a")
        usage.analyses_used = 1
        session.commit()
    initialize_saas(path)
    with factory() as session:
        assert session.get(SaaSTenantUsage, "tenant-a").analyses_used == 1
        assert len(session.scalars(select(SaaSAPIToken)).all()) == 2
    engine.dispose()
