from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest

from observatory.errors import ConfigurationError
from observatory.saas.backup import create_backup, file_sha256, restore_backup
from observatory.saas.database import (
    create_saas_engine,
    create_saas_session_factory,
    initialize_saas,
)
from observatory.saas.models import SaaSProject


def add_projects(database, prefix, count):
    engine = create_saas_engine(database)
    factory = create_saas_session_factory(engine)
    with factory() as session:
        for index in range(1, count + 1):
            session.add(
                SaaSProject(
                    id=f"{prefix}-{index}",
                    tenant_id="tenant-a",
                    name=f"{prefix}-{index}",
                    created_at=datetime(2026, 12, 3, 12, index, tzinfo=UTC),
                )
            )
        session.commit()
    engine.dispose()


def project_rows(database):
    engine = create_saas_engine(database)
    factory = create_saas_session_factory(engine)
    with factory() as session:
        projects = session.query(SaaSProject).order_by(SaaSProject.id).all()
        rows = [
            {
                "id": project.id,
                "name": project.name,
                "created_at": project.created_at.isoformat(),
            }
            for project in projects
        ]
    engine.dispose()
    return rows


def test_backup_restore_round_trip_preserves_prebackup_content(tmp_path):
    database = tmp_path / "working.sqlite"
    backup = tmp_path / "backup.sqlite"
    initialize_saas(database)
    add_projects(database, "before", 5)
    expected = project_rows(database)

    result = create_backup(database, backup)
    manifest = json.loads(result.manifest.read_text())
    assert manifest["snapshot_at"] == result.snapshot_at
    assert manifest["backup_sha256"] == file_sha256(backup)
    assert manifest["alembic_revision"] == "c41f0e28a9d2"
    assert manifest["integrity_check"] == "ok"
    backup_hash = file_sha256(backup)

    add_projects(database, "after", 2)
    assert len(project_rows(database)) == 7
    restored = restore_backup(backup, database, replace=True)
    assert restored.sha256 == backup_hash
    assert project_rows(database) == expected
    assert file_sha256(backup) == backup_hash

    add_projects(database, "after-recovery", 1)
    rows = project_rows(database)
    assert len(rows) == 6
    assert any(row["id"] == "after-recovery-1" for row in rows)


def test_restore_into_empty_destination_matches_original(tmp_path):
    source = tmp_path / "source.sqlite"
    backup = tmp_path / "backup.sqlite"
    restored = tmp_path / "restored.sqlite"
    initialize_saas(source)
    add_projects(source, "before", 5)
    create_backup(source, backup)
    restore_backup(backup, restored)
    assert project_rows(restored) == project_rows(source)


def test_restore_requires_replace_and_rejects_corruption(tmp_path):
    database = tmp_path / "working.sqlite"
    backup = tmp_path / "backup.sqlite"
    corrupt = tmp_path / "corrupt.sqlite"
    initialize_saas(database)
    add_projects(database, "before", 5)
    create_backup(database, backup)
    add_projects(database, "after", 2)
    current = project_rows(database)

    with pytest.raises(ConfigurationError, match="--replace"):
        restore_backup(backup, database)
    assert project_rows(database) == current

    corrupt.write_bytes(b"not a SQLite database")
    with pytest.raises(ConfigurationError, match="Invalid SQLite database"):
        restore_backup(backup=corrupt, database=database, replace=True)
    assert project_rows(database) == current


def test_backup_refuses_to_overwrite_existing_files(tmp_path):
    database = tmp_path / "working.sqlite"
    backup = tmp_path / "backup.sqlite"
    initialize_saas(database)
    backup.write_bytes(b"existing backup")
    with pytest.raises(ConfigurationError, match="must not already exist"):
        create_backup(database, backup)
    assert backup.read_bytes() == b"existing backup"
