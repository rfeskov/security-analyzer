from __future__ import annotations

import json

import respx
from tests.unit.test_dependency_graph import EDGES, NODES
from typer.testing import CliRunner

from observatory.cli import app
from observatory.storage.raw import read_manifest

BASE = "https://api.deps.dev/v3/systems/pypi/packages"


def mock_graph(respx_mock):
    graph_route = respx_mock.get(f"{BASE}/a/versions/1.0.0:dependencies").respond(
        json={"nodes": NODES, "edges": EDGES}
    )
    version_routes = []
    for index, node in enumerate(NODES):
        name = node["versionKey"]["name"]
        version = node["versionKey"]["version"]
        version_routes.append(
            respx_mock.get(f"{BASE}/{name}/versions/{version}").respond(
                json={
                    "versionKey": node["versionKey"],
                    "advisoryKeys": [{"id": "GHSA-ROOT" if index == 0 else "GHSA-C"}]
                    if index != 1
                    else [],
                }
            )
        )
    return graph_route, version_routes


@respx.mock(assert_all_called=True)
def test_graph_cli_collects_resumes_and_replays_without_network(tmp_path, respx_mock):
    graph_route, version_routes = mock_graph(respx_mock)
    raw_dir = tmp_path / "raw"
    output = tmp_path / "graph.json"
    arguments = [
        "graph",
        "--package",
        "pkg:pypi/a@1.0.0",
        "--raw-dir",
        str(raw_dir),
        "--output",
        str(output),
    ]
    runner = CliRunner()

    collected = runner.invoke(app, arguments)
    assert collected.exit_code == 0, collected.output
    assert "3 nodes, 1 root advisories, 1 dependency advisories" in collected.output
    assert graph_route.call_count == 1
    assert all(route.call_count == 1 for route in version_routes)
    assert all(
        request.headers.get("authorization") is None
        for route in [graph_route, *version_routes]
        for request, _ in route.calls
    )

    document = json.loads(output.read_text())
    run_id = document["snapshot"]["run_id"]
    original = output.read_bytes()
    resumed = runner.invoke(app, [*arguments, "--resume"])
    assert resumed.exit_code == 0, resumed.output
    assert graph_route.call_count == 1
    assert all(route.call_count == 1 for route in version_routes)
    assert output.read_bytes() == original

    replayed = runner.invoke(app, [*arguments, "--run-id", run_id])
    assert replayed.exit_code == 0, replayed.output
    assert output.read_bytes() == original
    assert graph_route.call_count == 1
    assert all(route.call_count == 1 for route in version_routes)

    entry = read_manifest(raw_dir, run_id)[0]
    (raw_dir / entry.storage_path).write_bytes(b"{}")
    tampered = runner.invoke(app, [*arguments, "--run-id", run_id])
    assert tampered.exit_code == 1
    assert "hash mismatch" in tampered.output


def test_graph_cli_rejects_invalid_input(tmp_path):
    runner = CliRunner()
    missing_version = runner.invoke(
        app,
        ["graph", "--package", "pkg:pypi/django", "--raw-dir", str(tmp_path)],
    )
    assert missing_version.exit_code == 1
    assert "exact package version" in missing_version.output

    incompatible = runner.invoke(
        app,
        [
            "graph",
            "--package",
            "pkg:pypi/django@5.2.16",
            "--raw-dir",
            str(tmp_path),
            "--run-id",
            "example",
            "--resume",
        ],
    )
    assert incompatible.exit_code == 1
    assert "mutually exclusive" in incompatible.output
