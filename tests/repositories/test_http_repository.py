from __future__ import annotations

import httpx
import pytest
import respx

from observatory.errors import ConfigurationError
from observatory.query.errors import ReportLookupError
from observatory.repositories.http import HttpReportRepository


def snapshot():
    return {
        "run_id": "run-1",
        "dataset_version": "0.1.0",
        "created_at": "2026-01-01T00:00:00Z",
        "source_code_version": "0.1.0",
        "source_code_commit": None,
        "research_config_sha256": "abc",
        "raw_object_count": 1,
        "observation_count": 1,
        "project_window_count": 1,
        "is_latest": True,
    }


@respx.mock
def test_http_repository_retries_transient_500(respx_mock):
    route = respx_mock.get("https://remote.test/api/v1/snapshots").mock(
        side_effect=[
            httpx.Response(500),
            httpx.Response(200, json=[snapshot()]),
        ]
    )
    repository = HttpReportRepository(
        "https://remote.test",
        retry_backoff_seconds=0,
    )
    try:
        assert len(repository.list_snapshots()) == 1
        assert route.call_count == 2
    finally:
        repository.close()


@respx.mock
def test_http_repository_timeout_and_invalid_response(respx_mock):
    respx_mock.get("https://remote.test/api/v1/snapshots/latest").mock(
        side_effect=httpx.ConnectTimeout("timeout")
    )
    respx_mock.get("https://remote.test/api/v1/snapshots/run-1").respond(content=b"not-json")
    repository = HttpReportRepository(
        "https://remote.test",
        retry_attempts=1,
        timeout_seconds=0.1,
    )
    try:
        with pytest.raises(ReportLookupError) as timeout:
            repository.get_snapshot("latest")
        assert timeout.value.code == "remote_timeout"
        with pytest.raises(ReportLookupError) as invalid:
            repository.get_snapshot("run-1")
        assert invalid.value.code == "remote_invalid_response"
    finally:
        repository.close()


@respx.mock
def test_http_repository_does_not_follow_redirects(respx_mock):
    route = respx_mock.get("https://remote.test/api/v1/snapshots/latest").respond(
        302,
        headers={"Location": "https://other.test/credentials"},
    )
    repository = HttpReportRepository("https://remote.test", token="secret")
    try:
        with pytest.raises(ReportLookupError) as redirect:
            repository.get_snapshot("latest")
        assert redirect.value.code == "remote_redirect"
        assert route.call_count == 1
        assert route.calls[0].request.headers["Authorization"] == "Bearer secret"
    finally:
        repository.close()


def test_http_repository_rejects_non_http_urls():
    with pytest.raises(ConfigurationError):
        HttpReportRepository("file:///tmp/data")
