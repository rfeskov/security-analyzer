from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any
from urllib.parse import urlencode

from fastapi import FastAPI, Query, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from observatory.query.errors import ReportLookupError
from observatory.query.service import ReportQueryService

_CLASSIFICATION_SHORT = {
    "fix_before_publication": "До публикации",
    "fix_at_publication": "В момент публикации",
    "fix_after_publication": "После публикации",
    "fixed_release_time_unknown": "Дата неизвестна",
    "no_fixed_release_observed": "Нет исправления",
    "publication_time_unknown": "Публикация неизвестна",
}


def register_web_routes(app: FastAPI, service: ReportQueryService) -> None:
    package = Path(__file__).parent
    templates = Jinja2Templates(directory=str(package / "templates"))
    templates.env.filters["percent"] = _percent
    templates.env.filters["datetime_utc"] = _datetime_utc
    templates.env.filters["number"] = _number
    templates.env.filters["classification_short"] = lambda value: _CLASSIFICATION_SHORT.get(
        value, value
    )
    app.state.templates = templates
    app.mount(
        "/static",
        StaticFiles(directory=str(package / "static")),
        name="static",
    )

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def overview(request: Request) -> HTMLResponse:
        snapshot = service.get_snapshot("latest")
        overview_data = service.get_overview(snapshot.run_id)
        projects = service.list_projects(snapshot.run_id, limit=6)
        chart = _classification_chart(overview_data.classifications)
        return _render(
            request,
            "overview.html",
            {
                "snapshot": snapshot,
                "overview": overview_data,
                "projects": projects.items,
                "chart_json": json.dumps(chart, ensure_ascii=False),
                "title": "Обзор",
            },
        )

    @app.get("/snapshots/{run_id}", response_class=HTMLResponse, include_in_schema=False)
    def snapshot_details(request: Request, run_id: str) -> HTMLResponse:
        return _snapshot_page(request, run_id)

    @app.get(
        "/snapshots/{run_id}/validation",
        response_class=HTMLResponse,
        include_in_schema=False,
    )
    def snapshot_validation(request: Request, run_id: str) -> HTMLResponse:
        return _snapshot_page(request, run_id)

    @app.get(
        "/snapshots/{run_id}/projects",
        response_class=HTMLResponse,
        include_in_schema=False,
    )
    def projects(
        request: Request,
        run_id: str,
        offset: Annotated[int, Query(ge=0)] = 0,
        limit: Annotated[int, Query(ge=1, le=50)] = 10,
        search: Annotated[str | None, Query(max_length=200)] = None,
        classification: Annotated[str | None, Query(max_length=64)] = None,
        mapping_status: Annotated[str | None, Query(max_length=64)] = None,
    ) -> HTMLResponse:
        snapshot = service.get_snapshot(run_id)
        page = service.list_projects(
            snapshot.run_id,
            offset=offset,
            limit=limit,
            search=search,
            classification=classification,
            mapping_status=mapping_status,
        )
        previous_url, next_url = _pagination_urls(request, page.total, limit, offset)
        context = {
            "snapshot": snapshot,
            "projects": page.items,
            "total": page.total,
            "limit": limit,
            "offset": offset,
            "search": search or "",
            "classification": classification or "",
            "mapping_status": mapping_status or "",
            "previous_url": previous_url,
            "next_url": next_url,
            "title": "Проекты",
        }
        if request.headers.get("hx-request") == "true":
            return _render(request, "partials/project_results.html", context)
        return _render(request, "projects.html", context)

    @app.get(
        "/snapshots/{run_id}/projects/{project_id}",
        response_class=HTMLResponse,
        include_in_schema=False,
    )
    def project_details(request: Request, run_id: str, project_id: str) -> HTMLResponse:
        snapshot = service.get_snapshot(run_id)
        project = service.get_project(snapshot.run_id, project_id)
        return _render(
            request,
            "project_detail.html",
            {
                "snapshot": snapshot,
                "project": project,
                "title": project.project_id,
            },
        )

    @app.get(
        "/snapshots/{run_id}/vulnerabilities/{vulnerability_id}",
        response_class=HTMLResponse,
        include_in_schema=False,
    )
    def vulnerability_details(
        request: Request,
        run_id: str,
        vulnerability_id: str,
        project_id: str | None = None,
    ) -> HTMLResponse:
        snapshot = service.get_snapshot(run_id)
        vulnerability = service.get_vulnerability(
            snapshot.run_id,
            vulnerability_id,
            project_id=project_id,
        )
        timeline = _timeline_events(vulnerability)
        return _render(
            request,
            "vulnerability_detail.html",
            {
                "snapshot": snapshot,
                "vulnerability": vulnerability,
                "timeline": timeline,
                "title": vulnerability.vulnerability_id,
            },
        )

    def _snapshot_page(request: Request, run_id: str) -> HTMLResponse:
        snapshot = service.get_snapshot(run_id)
        manifest = service.get_manifest(snapshot.run_id)
        validation = service.get_validation(snapshot.run_id)
        exclusions = service.list_exclusions(snapshot.run_id, limit=100)
        return _render(
            request,
            "snapshot_detail.html",
            {
                "snapshot": snapshot,
                "manifest": manifest,
                "validation": validation,
                "exclusions": exclusions,
                "title": f"Snapshot {snapshot.run_id}",
            },
        )


def render_lookup_error(request: Request, exc: ReportLookupError) -> HTMLResponse:
    return _render(
        request,
        "error.html",
        {
            "snapshot": None,
            "title": "Ресурс не найден" if exc.status_code == 404 else "Запрос не выполнен",
            "status_code": exc.status_code,
            "message": exc.message,
        },
        status_code=exc.status_code,
    )


def render_snapshot_error(request: Request) -> HTMLResponse:
    return _render(
        request,
        "error.html",
        {
            "snapshot": None,
            "title": "Snapshot недоступен",
            "status_code": 503,
            "message": "Хранилище snapshot временно недоступно. Попробуйте позже.",
        },
        status_code=503,
    )


def _render(
    request: Request,
    name: str,
    context: dict[str, Any],
    status_code: int = 200,
) -> HTMLResponse:
    context["request"] = request
    return request.app.state.templates.TemplateResponse(
        request=request,
        name=name,
        context=context,
        status_code=status_code,
    )


def _pagination_urls(
    request: Request,
    total: int,
    limit: int,
    offset: int,
) -> tuple[str | None, str | None]:
    parameters = dict(request.query_params)
    parameters["limit"] = str(limit)

    def url(new_offset: int) -> str:
        parameters["offset"] = str(new_offset)
        return f"{request.url.path}?{urlencode(parameters)}"

    previous_url = url(max(0, offset - limit)) if offset > 0 else None
    next_url = url(offset + limit) if offset + limit < total else None
    return previous_url, next_url


def _classification_chart(classifications: dict[str, int]) -> dict[str, Any]:
    ordered = sorted(
        classifications.items(),
        key=lambda item: _CLASSIFICATION_SHORT.get(item[0], item[0]),
    )
    labels = [_CLASSIFICATION_SHORT.get(value, value) for value, _ in ordered]
    counts = [count for _, count in ordered]
    return {
        "data": [
            {
                "type": "bar",
                "x": labels,
                "y": counts,
                "text": counts,
                "textposition": "auto",
                "marker": {"color": "#2563eb"},
                "hovertemplate": "%{x}: %{y}<extra></extra>",
            }
        ],
        "layout": {
            "margin": {"l": 40, "r": 20, "t": 20, "b": 110},
            "paper_bgcolor": "rgba(0,0,0,0)",
            "plot_bgcolor": "rgba(0,0,0,0)",
            "font": {"family": "system-ui, sans-serif", "color": "#172033"},
            "yaxis": {"title": "Уязвимости", "dtick": 1, "rangemode": "tozero"},
            "xaxis": {"tickangle": -25},
        },
    }


def _timeline_events(vulnerability: Any) -> list[dict[str, Any]]:
    publication = vulnerability.publication
    events = [
        {
            "label": "Исправленный релиз",
            "version": vulnerability.fix_observation.fixed_version,
            "at": vulnerability.fix_observation.fixed_release_at,
            "kind": "fix",
        },
        {"label": "NVD", "version": None, "at": publication.nvd_published_at, "kind": "nvd"},
        {"label": "GHSA", "version": None, "at": publication.ghsa_published_at, "kind": "ghsa"},
    ]
    return sorted(
        [event for event in events if event["at"] is not None],
        key=lambda event: event["at"],
    )


def _percent(value: float | None) -> str:
    return "Нет данных" if value is None else f"{value * 100:.1f}%"


def _datetime_utc(value: datetime | None) -> str:
    if value is None:
        return "Нет данных"
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).strftime("%d.%m.%Y %H:%M:%S UTC")


def _number(value: Any) -> str:
    return "Нет данных" if value is None else str(value)
