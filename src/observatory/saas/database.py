from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from observatory.saas.fixtures import PLANS, TENANTS, TEST_TOKENS, token_digest
from observatory.saas.models import (
    SaaSAPIToken,
    SaaSPlan,
    SaaSTenant,
    SaaSTenantUsage,
)
from observatory.storage.database import create_sqlite_engine, database_url


def migrate_saas(path: Path) -> None:
    migrations = Path(__file__).parent / "migrations"
    config = Config()
    config.set_main_option("script_location", str(migrations))
    config.set_main_option("sqlalchemy.url", database_url(path))
    command.upgrade(config, "head")


def create_saas_engine(path: Path) -> Engine:
    return create_sqlite_engine(path)


def create_saas_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False)


def seed_saas(session: Session) -> None:
    for code, plan_values in PLANS.items():
        if session.get(SaaSPlan, code) is None:
            session.add(SaaSPlan(code=code, **plan_values))
    for tenant_id, tenant_values in TENANTS.items():
        if session.get(SaaSTenant, tenant_id) is None:
            session.add(SaaSTenant(id=tenant_id, **tenant_values))
        if session.get(SaaSTenantUsage, tenant_id) is None:
            session.add(SaaSTenantUsage(tenant_id=tenant_id, analyses_used=0))
        if session.get(SaaSAPIToken, f"token-{tenant_id}") is None:
            session.add(
                SaaSAPIToken(
                    id=f"token-{tenant_id}",
                    tenant_id=tenant_id,
                    token_hash=token_digest(TEST_TOKENS[tenant_id]),
                )
            )
    session.commit()


def initialize_saas(path: Path) -> None:
    migrate_saas(path)
    engine = create_saas_engine(path)
    factory = create_saas_session_factory(engine)
    try:
        with factory() as session:
            seed_saas(session)
    finally:
        engine.dispose()
