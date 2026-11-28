from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Annotated, Any

from fastapi import FastAPI, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse

from observatory import __version__
from observatory.config import LoadedConfig, load_config
from observatory.errors import ConfigurationError, SnapshotError
from observatory.presentation.dto import (
    DatasetManifestView,
    ExclusionView,
    HealthView,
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
from observatory.query.service import ReportQueryService
from observatory.web.routes import register_web_routes, render_lookup_error, render_snapshot_error

Offset = Annotated[int, Query(ge=0)]
Limit = Annotated[int, Query(ge=1, le=100)]
Classification = Annotated[str | None, Query(max_length=64)]
Search = Annotated[str | None, Query(max_length=200)]


def create_app(config: LoadedConfig | None = None) -> FastAPI:
    if config is None:
        config_path = os.environ.get("OBSERVATORY_CONFIG")
        if not config_path:
            raise ConfigurationError("OBSERVATORY_CONFIG must point to a study YAML file")
        config = load_config(Path(config_path))
    service = ReportQueryService(config)
    app = FastAPI(
        title="OpenSource Security Observatory",
        version=__version__,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/v1/openapi.json",
    )
    app.state.report_service = service

    @app.middleware("http")
    async def security_headers(request: Request, call_next: Any) -> Any:
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-store"
        if request.url.path == "/api/docs":
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; script-src 'self' https://cdn.jsdelivr.net; "
                "style-src 'self' https://cdn.jsdelivr.net 'unsafe-inline'; "
                "img-src 'self' data:"
            )
        elif request.url.path.startswith("/api/"):
            response.headers["Content-Security-Policy"] = "default-src 'none'"
        else:
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; script-src 'self'; "
                "style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                "connect-src 'self'; font-src 'self'; object-src 'none'; "
                "base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
            )
        return response

    @app.exception_handler(ReportLookupError)
    async def lookup_error(request: Request, exc: ReportLookupError) -> JSONResponse | HTMLResponse:
        if not request.url.path.startswith("/api/"):
            return render_lookup_error(request, exc)
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": exc.code, "message": exc.message}},
        )

    @app.exception_handler(SnapshotError)
    async def snapshot_error(request: Request, __: SnapshotError) -> JSONResponse | HTMLResponse:
        if not request.url.path.startswith("/api/"):
            return render_snapshot_error(request)
        return JSONResponse(
            status_code=503,
            content={
                "error": {
                    "code": "snapshot_unavailable",
                    "message": "Snapshot storage is unavailable",
                }
            },
        )

    @app.get("/api/v1", include_in_schema=False)
    def root() -> dict[str, str]:
        return {
            "service": "OpenSource Security Observatory",
            "version": __version__,
            "docs": "/api/docs",
            "snapshots": "/api/v1/snapshots",
        }

    @app.get("/api/v1/health", response_model=HealthView, tags=["system"])
    def health() -> HealthView:
        return HealthView(
            status="ok",
            service="opensource-security-observatory",
            version=__version__,
        )

    @app.get("/api/v1/snapshots", response_model=list[SnapshotSummary], tags=["snapshots"])
    def snapshots() -> list[SnapshotSummary]:
        return service.list_snapshots()

    @app.get(
        "/api/v1/snapshots/latest",
        response_model=SnapshotSummary,
        tags=["snapshots"],
    )
    def latest_snapshot() -> SnapshotSummary:
        return service.get_snapshot("latest")

    @app.get(
        "/api/v1/snapshots/{run_id}",
        response_model=SnapshotSummary,
        tags=["snapshots"],
    )
    def snapshot(run_id: str) -> SnapshotSummary:
        return service.get_snapshot(run_id)

    @app.get(
        "/api/v1/snapshots/{run_id}/manifest",
        response_model=DatasetManifestView,
        tags=["snapshots"],
    )
    def manifest(run_id: str) -> DatasetManifestView:
        return service.get_manifest(run_id)

    @app.get(
        "/api/v1/snapshots/{run_id}/overview",
        response_model=OverviewView,
        tags=["snapshots"],
    )
    def overview(run_id: str) -> OverviewView:
        return service.get_overview(run_id)

    @app.get(
        "/api/v1/snapshots/{run_id}/projects",
        response_model=Page[ProjectSummary],
        tags=["projects"],
    )
    def projects(
        run_id: str,
        offset: Offset = 0,
        limit: Limit = 50,
        search: Search = None,
        classification: Classification = None,
        mapping_status: Annotated[str | None, Query(max_length=64)] = None,
    ) -> Page[ProjectSummary]:
        return service.list_projects(
            run_id,
            offset=offset,
            limit=limit,
            search=search,
            classification=classification,
            mapping_status=mapping_status,
        )

    @app.get(
        "/api/v1/snapshots/{run_id}/projects/{project_id}",
        response_model=ProjectDetails,
        tags=["projects"],
    )
    def project(run_id: str, project_id: str) -> ProjectDetails:
        return service.get_project(run_id, project_id)

    @app.get(
        "/api/v1/snapshots/{run_id}/projects/{project_id}/vulnerabilities",
        response_model=Page[VulnerabilitySummary],
        tags=["vulnerabilities"],
    )
    def project_vulnerabilities(
        run_id: str,
        project_id: str,
        offset: Offset = 0,
        limit: Limit = 50,
        classification: Classification = None,
    ) -> Page[VulnerabilitySummary]:
        return service.list_vulnerabilities(
            run_id,
            project_id,
            offset=offset,
            limit=limit,
            classification=classification,
        )

    @app.get(
        "/api/v1/snapshots/{run_id}/vulnerabilities/{vulnerability_id}",
        response_model=VulnerabilityDetails,
        tags=["vulnerabilities"],
    )
    def vulnerability(
        run_id: str,
        vulnerability_id: str,
        project_id: str | None = None,
    ) -> VulnerabilityDetails:
        return service.get_vulnerability(run_id, vulnerability_id, project_id=project_id)

    @app.get(
        "/api/v1/snapshots/{run_id}/validation",
        response_model=ValidationView,
        tags=["validation"],
    )
    def validation(run_id: str) -> ValidationView:
        return service.get_validation(run_id)

    @app.get(
        "/api/v1/snapshots/{run_id}/exclusions",
        response_model=Page[ExclusionView],
        tags=["validation"],
    )
    def exclusions(
        run_id: str,
        offset: Offset = 0,
        limit: Limit = 100,
    ) -> Page[ExclusionView]:
        return service.list_exclusions(run_id, offset=offset, limit=limit)

    @app.get(
        "/api/v1/snapshots/{run_id}/exports/profile.json",
        include_in_schema=False,
    )
    def export_profile(run_id: str) -> JSONResponse:
        service.get_snapshot(run_id)
        return JSONResponse(service.profile_document())

    @app.get(
        "/api/v1/snapshots/{run_id}/exports/observations.csv",
        include_in_schema=False,
    )
    def export_observations(run_id: str) -> PlainTextResponse:
        snapshot = service.get_snapshot(run_id)
        filename = re.sub(r"[^A-Za-z0-9_.-]", "_", snapshot.run_id)
        return PlainTextResponse(
            service.export_observations_csv(run_id),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="observations-{filename}.csv"'},
        )

    @app.get(
        "/api/v1/snapshots/{run_id}/exports/{artifact_name}.parquet",
        include_in_schema=False,
    )
    def export_parquet(run_id: str, artifact_name: str) -> FileResponse:
        path = service.get_artifact_path(run_id, artifact_name)
        return FileResponse(
            path,
            filename=path.name,
            media_type="application/vnd.apache.parquet",
        )

    register_web_routes(app, service)
    return app
