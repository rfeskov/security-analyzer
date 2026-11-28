from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import quote

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker


def database_url(path: Path, read_only: bool = False) -> str:
    resolved = str(path.resolve())
    if read_only:
        return f"sqlite:///file:{quote(resolved)}?mode=ro&uri=true"
    return "sqlite:///" + resolved


def create_sqlite_engine(path: Path, read_only: bool = False) -> Engine:
    if not read_only:
        path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        database_url(path, read_only),
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(dbapi_connection: object, _: object) -> None:
        cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    return engine


def migrate(path: Path) -> None:
    migrations = Path(__file__).parent / "migrations"
    config = Config()
    config.set_main_option("script_location", str(migrations))
    config.set_main_option("sqlalchemy.url", database_url(path))
    command.upgrade(config, "head")


@contextmanager
def session_scope(path: Path, read_only: bool = False) -> Iterator[Session]:
    engine = create_sqlite_engine(path, read_only)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    session = factory()
    try:
        yield session
        if read_only:
            session.rollback()
        else:
            session.commit()
    except BaseException:
        session.rollback()
        raise
    finally:
        session.close()
        engine.dispose()
