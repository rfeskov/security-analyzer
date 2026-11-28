from __future__ import annotations

import time
from json import JSONDecodeError
from typing import Any, TypeVar
from urllib.parse import quote, urlsplit

import httpx
from pydantic import BaseModel, TypeAdapter, ValidationError

from observatory import __version__
from observatory.errors import ConfigurationError
from observatory.presentation.dto import (
    DatasetManifestView,
    ExclusionView,
    OverviewView,
    Page,
    ProjectDetails,
    ProjectSummary,
    SnapshotSummary,
    ValidationView,
    VulnerabilityDetails,
    VulnerabilitySummary,
)
from observatory.query.errors import ReportLookupError

M = TypeVar("M", bound=BaseModel)


class HttpReportRepository:
    def __init__(
        self,
        base_url: str,
        *,
        token: str | None = None,
        timeout_seconds: float = 10,
        retry_attempts: int = 2,
        retry_backoff_seconds: float = 0.2,
    ) -> None:
        parsed = urlsplit(base_url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ConfigurationError("Remote API URL must use http(s) and include a host")
        if parsed.query or parsed.fragment:
            raise ConfigurationError("Remote API URL must not contain query or fragment")
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.retry_attempts = max(1, retry_attempts)
        self.retry_backoff_seconds = retry_backoff_seconds
        headers = {"User-Agent": f"opensource-security-observatory/{__version__}"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        self.client = httpx.Client(
            timeout=httpx.Timeout(timeout_seconds),
            headers=headers,
            follow_redirects=False,
        )

    def close(self) -> None:
        self.client.close()

    def list_snapshots(self) -> list[SnapshotSummary]:
        response = self._request("GET", "/api/v1/snapshots")
        try:
            return TypeAdapter(list[SnapshotSummary]).validate_python(response.json())
        except (JSONDecodeError, ValidationError) as exc:
            raise self._invalid_response() from exc

    def get_snapshot(self, run_id: str) -> SnapshotSummary:
        path = "/api/v1/snapshots/latest" if run_id == "latest" else self._snapshot_path(run_id)
        return self._model(path, SnapshotSummary)

    def get_manifest(self, run_id: str) -> DatasetManifestView:
        return self._model(f"{self._snapshot_path(run_id)}/manifest", DatasetManifestView)

    def get_overview(self, run_id: str) -> OverviewView:
        return self._model(f"{self._snapshot_path(run_id)}/overview", OverviewView)

    def list_projects(
        self,
        run_id: str,
        *,
        offset: int = 0,
        limit: int = 50,
        search: str | None = None,
        classification: str | None = None,
        mapping_status: str | None = None,
    ) -> Page[ProjectSummary]:
        params = {
            "offset": offset,
            "limit": limit,
            "search": search,
            "classification": classification,
            "mapping_status": mapping_status,
        }
        return self._model(
            f"{self._snapshot_path(run_id)}/projects",
            Page[ProjectSummary],
            params=params,
        )

    def get_project(self, run_id: str, project_id: str) -> ProjectDetails:
        return self._model(
            f"{self._snapshot_path(run_id)}/projects/{quote(project_id, safe='')}",
            ProjectDetails,
        )

    def list_vulnerabilities(
        self,
        run_id: str,
        project_id: str,
        *,
        offset: int = 0,
        limit: int = 50,
        classification: str | None = None,
    ) -> Page[VulnerabilitySummary]:
        return self._model(
            f"{self._snapshot_path(run_id)}/projects/{quote(project_id, safe='')}/vulnerabilities",
            Page[VulnerabilitySummary],
            params={"offset": offset, "limit": limit, "classification": classification},
        )

    def get_vulnerability(
        self,
        run_id: str,
        vulnerability_id: str,
        *,
        project_id: str | None = None,
    ) -> VulnerabilityDetails:
        return self._model(
            f"{self._snapshot_path(run_id)}/vulnerabilities/{quote(vulnerability_id, safe='')}",
            VulnerabilityDetails,
            params={"project_id": project_id},
        )

    def get_validation(self, run_id: str) -> ValidationView:
        return self._model(f"{self._snapshot_path(run_id)}/validation", ValidationView)

    def list_exclusions(
        self,
        run_id: str,
        *,
        offset: int = 0,
        limit: int = 100,
    ) -> Page[ExclusionView]:
        return self._model(
            f"{self._snapshot_path(run_id)}/exclusions",
            Page[ExclusionView],
            params={"offset": offset, "limit": limit},
        )

    def export_observations_csv(self, run_id: str) -> str:
        response = self._request("GET", f"{self._snapshot_path(run_id)}/exports/observations.csv")
        return response.text

    def _snapshot_path(self, run_id: str) -> str:
        return f"/api/v1/snapshots/{quote(run_id, safe='')}"

    def _model(
        self,
        path: str,
        model: type[M],
        params: dict[str, Any] | None = None,
    ) -> M:
        response = self._request("GET", path, params=params)
        try:
            return model.model_validate(response.json())
        except (JSONDecodeError, ValidationError) as exc:
            raise self._invalid_response() from exc

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
    ) -> httpx.Response:
        clean_params = {key: value for key, value in (params or {}).items() if value is not None}
        for attempt in range(self.retry_attempts):
            try:
                response = self.client.request(
                    method,
                    self.base_url + path,
                    params=clean_params,
                )
            except httpx.TimeoutException as exc:
                if attempt + 1 < self.retry_attempts:
                    self._sleep(attempt)
                    continue
                raise ReportLookupError(
                    503,
                    "remote_timeout",
                    f"Remote API timed out after {self.timeout_seconds:g}s",
                ) from exc
            except httpx.TransportError as exc:
                if attempt + 1 < self.retry_attempts:
                    self._sleep(attempt)
                    continue
                raise ReportLookupError(
                    503,
                    "remote_unavailable",
                    f"Cannot reach remote API at {self.base_url}",
                ) from exc
            if response.status_code >= 500 and attempt + 1 < self.retry_attempts:
                self._sleep(attempt)
                continue
            if 300 <= response.status_code < 400:
                raise ReportLookupError(
                    502,
                    "remote_redirect",
                    "Remote API returned an unexpected redirect",
                )
            if response.status_code >= 400:
                raise self._response_error(response)
            return response
        raise ReportLookupError(503, "remote_unavailable", "Remote API retries exhausted")

    @staticmethod
    def _response_error(response: httpx.Response) -> ReportLookupError:
        code = "remote_api_error"
        message = f"Remote API returned HTTP {response.status_code}"
        try:
            body = response.json()
            error = body.get("error", {}) if isinstance(body, dict) else {}
            if isinstance(error, dict):
                code = error.get("code", code)
                message = error.get("message", message)
            elif response.status_code == 422:
                code = "invalid_request"
                message = "Remote API rejected the request parameters"
        except JSONDecodeError:
            pass
        return ReportLookupError(response.status_code, code, message)

    @staticmethod
    def _invalid_response() -> ReportLookupError:
        return ReportLookupError(
            502,
            "remote_invalid_response",
            "Remote API returned an invalid response",
        )

    def _sleep(self, attempt: int) -> None:
        time.sleep(self.retry_backoff_seconds * (2**attempt))
