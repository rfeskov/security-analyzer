from __future__ import annotations

import respx
from httpx import Response

from observatory.collectors.http import HttpClient


@respx.mock
def test_http_client_retries_transient_response(respx_mock):
    route = respx_mock.get("https://example.test/data").mock(
        side_effect=[Response(503), Response(200, json={"ok": True})]
    )
    with HttpClient(timeout_seconds=1, retry_attempts=2) as client:
        result = client.get("https://example.test/data")
    assert result.data == {"ok": True}
    assert route.call_count == 2


@respx.mock
def test_http_client_honors_rate_limit_response(respx_mock):
    route = respx_mock.get("https://example.test/data").mock(
        side_effect=[
            Response(429, headers={"Retry-After": "0"}, json={"message": "limited"}),
            Response(200, json={"ok": True}),
        ]
    )
    with HttpClient(timeout_seconds=1, retry_attempts=2) as client:
        result = client.get("https://example.test/data")
    assert result.status_code == 200
    assert route.call_count == 2


@respx.mock
def test_http_client_can_return_expected_404(respx_mock):
    respx_mock.get("https://example.test/missing").respond(404, json={"error": "missing"})
    with HttpClient(timeout_seconds=1, retry_attempts=1) as client:
        result = client.get("https://example.test/missing", allowed_statuses=(200, 404))
    assert result.status_code == 404
    assert result.data == {"error": "missing"}


@respx.mock
def test_github_token_is_never_sent_to_other_hosts(respx_mock):
    github = respx_mock.get("https://api.github.com/advisories/test").respond(json={})
    osv = respx_mock.get("https://api.osv.dev/v1/vulns/test").respond(json={})
    depsdev = respx_mock.get("https://api.deps.dev/v3/test").respond(json={})
    with HttpClient(timeout_seconds=1, retry_attempts=1, github_token="secret") as client:
        client.get("https://api.github.com/advisories/test")
        client.get("https://api.osv.dev/v1/vulns/test")
        client.get("https://api.deps.dev/v3/test")
    assert github.calls[0].request.headers["Authorization"] == "Bearer secret"
    assert "Authorization" not in osv.calls[0].request.headers
    assert "Authorization" not in depsdev.calls[0].request.headers


@respx.mock
def test_expected_non_json_error_response_is_preserved(respx_mock):
    respx_mock.get("https://example.test/missing-text").respond(404, content=b"Not Found")
    with HttpClient(timeout_seconds=1, retry_attempts=1) as client:
        result = client.get(
            "https://example.test/missing-text",
            allowed_statuses=(200, 404),
        )
    assert result.status_code == 404
    assert result.content == b"Not Found"
    assert result.data is None
