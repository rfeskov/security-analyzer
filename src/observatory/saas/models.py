from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class SaaSBase(DeclarativeBase):
    pass


class SaaSPlan(SaaSBase):
    __tablename__ = "saas_plans"

    code: Mapped[str] = mapped_column(String, primary_key=True)
    analysis_limit: Mapped[int] = mapped_column(Integer)


class SaaSTenant(SaaSBase):
    __tablename__ = "saas_tenants"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String)
    plan_code: Mapped[str] = mapped_column(ForeignKey("saas_plans.code"))


class SaaSAPIToken(SaaSBase):
    __tablename__ = "saas_api_tokens"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("saas_tenants.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)


class SaaSProject(SaaSBase):
    __tablename__ = "saas_projects"
    __table_args__ = (UniqueConstraint("id", "tenant_id", name="uq_saas_project_tenant"),)

    id: Mapped[str] = mapped_column(String, primary_key=True)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("saas_tenants.id"), index=True)
    name: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SaaSAnalysis(SaaSBase):
    __tablename__ = "saas_analyses"
    __table_args__ = (
        ForeignKeyConstraint(
            ["project_id", "tenant_id"],
            ["saas_projects.id", "saas_projects.tenant_id"],
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("saas_tenants.id"), index=True)
    project_id: Mapped[str] = mapped_column(String, index=True)
    status: Mapped[str] = mapped_column(String)
    input_json: Mapped[dict[str, Any]] = mapped_column(JSON)
    report_json: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SaaSTenantUsage(SaaSBase):
    __tablename__ = "saas_tenant_usage"

    tenant_id: Mapped[str] = mapped_column(ForeignKey("saas_tenants.id"), primary_key=True)
    analyses_used: Mapped[int] = mapped_column(Integer, default=0)
