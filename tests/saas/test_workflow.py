from __future__ import annotations

from tests.saas.conftest import auth

from observatory.saas.fixtures import sample_manifest


def create_project(client, tenant: str, name: str) -> str:
    response = client.post("/api/v1/projects", headers=auth(tenant), json={"name": name})
    assert response.status_code == 201
    return response.json()["id"]


def create_analysis(client, tenant: str, project_id: str, manifest: dict | None = None):
    return client.post(
        f"/api/v1/projects/{project_id}/analyses",
        headers=auth(tenant),
        json={"manifest": manifest or sample_manifest()},
    )


def test_both_tenants_complete_workflow_and_analysis_is_isolated(client):
    project_a = create_project(client, "tenant-a", "A shop")
    project_b = create_project(client, "tenant-b", "B client")
    analysis_a = create_analysis(client, "tenant-a", project_a)
    analysis_b = create_analysis(client, "tenant-b", project_b)
    assert analysis_a.status_code == 201
    assert analysis_b.status_code == 201
    a_id = analysis_a.json()["id"]
    b_id = analysis_b.json()["id"]

    report = analysis_a.json()["report"]
    assert report["synthetic"] is True
    assert report["status"] == "complete"
    assert report["metrics"] == {
        "node_count": 3,
        "edge_count": 2,
        "direct_dependency_count": 1,
        "transitive_dependency_count": 1,
        "unreachable_dependency_count": 0,
        "max_depth": 2,
        "root_advisory_count": 0,
        "dependency_advisory_count": 1,
        "dependency_nodes_with_advisories": 1,
        "unavailable_advisory_metadata_count": 0,
    }
    assert len(report["vulnerable_paths"]) == 1
    path = report["vulnerable_paths"][0]
    assert path["advisory_id"] == "SYNTH-DEMO-0001"
    assert path["scope"] == "dependency"
    assert [step["node_index"] for step in path["path_nodes"]] == [0, 1, 2]
    assert analysis_b.json()["report"] == report

    assert [
        item["id"] for item in client.get("/api/v1/analyses", headers=auth("tenant-a")).json()
    ] == [a_id]
    assert [
        item["id"] for item in client.get("/api/v1/analyses", headers=auth("tenant-b")).json()
    ] == [b_id]
    assert client.get(f"/api/v1/analyses/{b_id}", headers=auth("tenant-a")).status_code == 404
    intact = client.get(f"/api/v1/analyses/{b_id}", headers=auth("tenant-b"))
    assert intact.status_code == 200
    assert intact.json() == analysis_b.json()


def test_cycle_is_supported_and_invalid_edge_does_not_create_analysis(client):
    project_id = create_project(client, "tenant-a", "Cycle")
    manifest = sample_manifest()
    manifest["edges"].append({"from_node": 1, "to_node": 0, "requirement": "==1.0.0"})
    created = create_analysis(client, "tenant-a", project_id, manifest)
    assert created.status_code == 201
    assert created.json()["report"]["metrics"]["max_depth"] == 2

    invalid = sample_manifest()
    invalid["edges"].append({"from_node": 0, "to_node": 99})
    rejected = create_analysis(client, "tenant-a", project_id, invalid)
    assert rejected.status_code == 422
    analyses = client.get("/api/v1/analyses", headers=auth("tenant-a")).json()
    assert [item["id"] for item in analyses] == [created.json()["id"]]


def test_cannot_create_analysis_for_another_tenants_project(client):
    project_b = create_project(client, "tenant-b", "B project")
    response = create_analysis(client, "tenant-a", project_b)
    assert response.status_code == 404
    assert client.get("/api/v1/analyses", headers=auth("tenant-a")).json() == []
    assert client.get("/api/v1/analyses", headers=auth("tenant-b")).json() == []
