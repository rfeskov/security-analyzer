from __future__ import annotations

import hmac
from collections.abc import Iterator
from pathlib import Path
from typing import Annotated, Any, cast

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.orm import Session

from observatory import __version__
from observatory.saas.database import (
    create_saas_engine,
    create_saas_session_factory,
    initialize_saas,
)
from observatory.saas.fixtures import token_digest
from observatory.saas.models import (
    SaaSAnalysis,
    SaaSAPIToken,
    SaaSPlan,
    SaaSProject,
    SaaSTenant,
    SaaSTenantUsage,
)
from observatory.saas.schemas import (
    AnalysisCreateRequest,
    AnalysisResponse,
    HealthResponse,
    MeResponse,
    ProjectCreateRequest,
    ProjectResponse,
)
from observatory.saas.service import (
    TenantContext,
    analysis_for_tenant,
    analysis_response,
    build_synthetic_report,
    new_identifier,
    project_for_tenant,
    utc_now,
)

bearer = HTTPBearer(auto_error=False)


def get_session(request: Request) -> Iterator[Session]:
    factory = request.app.state.saas_session_factory
    with factory() as session:
        yield session


SessionDependency = Annotated[Session, Depends(get_session)]


def get_tenant(
    session: SessionDependency,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)] = None,
) -> TenantContext:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise unauthorized()
    candidate = token_digest(credentials.credentials)
    token = session.scalar(select(SaaSAPIToken).where(SaaSAPIToken.token_hash == candidate))
    if token is None or not hmac.compare_digest(token.token_hash, candidate):
        raise unauthorized()
    tenant = session.get(SaaSTenant, token.tenant_id)
    usage = session.get(SaaSTenantUsage, token.tenant_id)
    if tenant is None or usage is None:
        raise unauthorized()
    plan = session.get(SaaSPlan, tenant.plan_code)
    if plan is None:
        raise unauthorized()
    return TenantContext(
        id=tenant.id,
        organization=tenant.name,
        plan=plan.code,
        analysis_limit=plan.analysis_limit,
        analyses_used=usage.analyses_used,
    )


TenantDependency = Annotated[TenantContext, Depends(get_tenant)]


def unauthorized() -> HTTPException:
    return HTTPException(
        status_code=401,
        detail={"code": "invalid_credentials", "message": "Valid Bearer credentials required"},
        headers={"WWW-Authenticate": "Bearer"},
    )


def not_found() -> HTTPException:
    return HTTPException(status_code=404, detail={"code": "not_found"})


def consume_allowance(session: Session, tenant: TenantContext) -> None:
    result = cast(
        CursorResult[Any],
        session.execute(
            update(SaaSTenantUsage)
            .where(
                SaaSTenantUsage.tenant_id == tenant.id,
                SaaSTenantUsage.analyses_used < tenant.analysis_limit,
            )
            .values(analyses_used=SaaSTenantUsage.analyses_used + 1)
        ),
    )
    if result.rowcount == 1:
        return
    session.rollback()
    usage = session.get(SaaSTenantUsage, tenant.id)
    used = usage.analyses_used if usage is not None else tenant.analyses_used
    raise HTTPException(
        status_code=429,
        detail={
            "code": "plan_limit_exceeded",
            "plan": tenant.plan,
            "limit": tenant.analysis_limit,
            "used": used,
        },
    )


def create_saas_app(database_path: Path, initialize: bool = False) -> FastAPI:
    if initialize:
        initialize_saas(database_path)
    engine = create_saas_engine(database_path)
    app = FastAPI(
        title="Dependency Security SaaS",
        version=__version__,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/v1/openapi.json",
    )
    app.state.saas_engine = engine
    app.state.saas_session_factory = create_saas_session_factory(engine)

    @app.middleware("http")
    async def security_headers(request: Request, call_next: Any) -> Any:
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/", include_in_schema=False)
    def root() -> dict[str, str]:
        return {"service": "Dependency Security SaaS", "docs": "/api/docs"}

    @app.get("/health", response_model=HealthResponse, tags=["system"])
    def health() -> HealthResponse:
        return HealthResponse()

    @app.get("/api/v1/me", response_model=MeResponse, tags=["tenancy"])
    def me(tenant: TenantDependency) -> MeResponse:
        return MeResponse(
            tenant_id=tenant.id,
            organization=tenant.organization,
            plan=tenant.plan,
            analysis_limit=tenant.analysis_limit,
            analyses_used=tenant.analyses_used,
            analyses_remaining=max(tenant.analysis_limit - tenant.analyses_used, 0),
        )

    @app.post(
        "/api/v1/projects",
        response_model=ProjectResponse,
        status_code=201,
        tags=["projects"],
    )
    def create_project(
        payload: ProjectCreateRequest,
        session: SessionDependency,
        tenant: TenantDependency,
    ) -> SaaSProject:
        project = SaaSProject(
            id=new_identifier(),
            tenant_id=tenant.id,
            name=payload.name,
            created_at=utc_now(),
        )
        session.add(project)
        session.commit()
        return project

    @app.get("/api/v1/projects", response_model=list[ProjectResponse], tags=["projects"])
    def list_projects(
        session: SessionDependency,
        tenant: TenantDependency,
    ) -> list[SaaSProject]:
        return list(
            session.scalars(
                select(SaaSProject)
                .where(SaaSProject.tenant_id == tenant.id)
                .order_by(SaaSProject.created_at, SaaSProject.id)
            )
        )

    @app.get(
        "/api/v1/projects/{project_id}",
        response_model=ProjectResponse,
        tags=["projects"],
    )
    def get_project(
        project_id: str,
        session: SessionDependency,
        tenant: TenantDependency,
    ) -> SaaSProject:
        project = project_for_tenant(session, project_id, tenant.id)
        if project is None:
            raise not_found()
        return project

    @app.post(
        "/api/v1/projects/{project_id}/analyses",
        response_model=AnalysisResponse,
        status_code=201,
        tags=["analyses"],
    )
    def create_analysis(
        project_id: str,
        payload: AnalysisCreateRequest,
        session: SessionDependency,
        tenant: TenantDependency,
    ) -> AnalysisResponse:
        if project_for_tenant(session, project_id, tenant.id) is None:
            raise not_found()
        analysis = SaaSAnalysis(
            id=new_identifier(),
            tenant_id=tenant.id,
            project_id=project_id,
            status="completed",
            input_json=payload.manifest.model_dump(),
            report_json=build_synthetic_report(payload.manifest),
            created_at=utc_now(),
        )
        consume_allowance(session, tenant)
        try:
            session.add(analysis)
            session.commit()
        except BaseException:
            session.rollback()
            raise
        return analysis_response(analysis)

    @app.get("/api/v1/analyses", response_model=list[AnalysisResponse], tags=["analyses"])
    def list_analyses(
        session: SessionDependency,
        tenant: TenantDependency,
    ) -> list[AnalysisResponse]:
        analyses = session.scalars(
            select(SaaSAnalysis)
            .where(SaaSAnalysis.tenant_id == tenant.id)
            .order_by(SaaSAnalysis.created_at, SaaSAnalysis.id)
        )
        return [analysis_response(analysis) for analysis in analyses]

    @app.get(
        "/api/v1/analyses/{analysis_id}",
        response_model=AnalysisResponse,
        tags=["analyses"],
    )
    def get_analysis(
        analysis_id: str,
        session: SessionDependency,
        tenant: TenantDependency,
    ) -> AnalysisResponse:
        analysis = analysis_for_tenant(session, analysis_id, tenant.id)
        if analysis is None:
            raise not_found()
        return analysis_response(analysis)

    return app
