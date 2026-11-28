from __future__ import annotations

from sqlalchemy import inspect

from observatory.storage.database import create_sqlite_engine, migrate


def test_migrations_create_expected_schema(tmp_path):
    path = tmp_path / "observatory.sqlite"
    migrate(path)
    engine = create_sqlite_engine(path)
    tables = set(inspect(engine).get_table_names())
    assert {
        "projects",
        "vulnerabilities",
        "affected_ranges",
        "releases",
        "fix_observations",
        "project_windows",
        "commits",
        "evidence",
        "exclusions",
    } <= tables
    engine.dispose()
