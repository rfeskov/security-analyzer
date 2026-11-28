"""Initial isolated SaaS schema.

Revision ID: c41f0e28a9d2
Revises:
Create Date: 2026-11-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c41f0e28a9d2"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "saas_plans",
        sa.Column("code", sa.String(), primary_key=True),
        sa.Column("analysis_limit", sa.Integer(), nullable=False),
        sa.CheckConstraint("analysis_limit > 0", name="ck_saas_plan_limit_positive"),
    )
    op.create_table(
        "saas_tenants",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("plan_code", sa.String(), sa.ForeignKey("saas_plans.code"), nullable=False),
    )
    op.create_table(
        "saas_api_tokens",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("tenant_id", sa.String(), sa.ForeignKey("saas_tenants.id"), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False, unique=True),
    )
    op.create_index("ix_saas_api_tokens_tenant_id", "saas_api_tokens", ["tenant_id"])
    op.create_table(
        "saas_projects",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("tenant_id", sa.String(), sa.ForeignKey("saas_tenants.id"), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("id", "tenant_id", name="uq_saas_project_tenant"),
    )
    op.create_index("ix_saas_projects_tenant_id", "saas_projects", ["tenant_id"])
    op.create_table(
        "saas_analyses",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("tenant_id", sa.String(), sa.ForeignKey("saas_tenants.id"), nullable=False),
        sa.Column("project_id", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("input_json", sa.JSON(), nullable=False),
        sa.Column("report_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["project_id", "tenant_id"],
            ["saas_projects.id", "saas_projects.tenant_id"],
        ),
    )
    op.create_index("ix_saas_analyses_tenant_id", "saas_analyses", ["tenant_id"])
    op.create_index("ix_saas_analyses_project_id", "saas_analyses", ["project_id"])
    op.create_table(
        "saas_tenant_usage",
        sa.Column(
            "tenant_id",
            sa.String(),
            sa.ForeignKey("saas_tenants.id"),
            primary_key=True,
        ),
        sa.Column("analyses_used", sa.Integer(), nullable=False),
        sa.CheckConstraint("analyses_used >= 0", name="ck_saas_usage_nonnegative"),
    )


def downgrade() -> None:
    op.drop_table("saas_tenant_usage")
    op.drop_table("saas_analyses")
    op.drop_table("saas_projects")
    op.drop_table("saas_api_tokens")
    op.drop_table("saas_tenants")
    op.drop_table("saas_plans")
