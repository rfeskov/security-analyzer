from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import quote

from observatory import __version__
from observatory.errors import ConfigurationError


@dataclass(frozen=True)
class BackupResult:
    output: Path
    manifest: Path
    snapshot_at: str
    completed_at: str
    sha256: str


@dataclass(frozen=True)
class RestoreResult:
    database: Path
    restored_at: str
    sha256: str


def utc_timestamp() -> str:
    return datetime.now(UTC).isoformat()


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def read_only_connection(path: Path) -> sqlite3.Connection:
    if not path.is_file():
        raise ConfigurationError(f"SQLite database does not exist: {path}")
    uri = f"file:{quote(str(path.resolve()), safe='/')}?mode=ro"
    return sqlite3.connect(uri, uri=True, isolation_level=None)


def validate_sqlite(path: Path) -> None:
    try:
        with closing(read_only_connection(path)) as connection:
            integrity = connection.execute("PRAGMA integrity_check").fetchall()
            if integrity != [("ok",)]:
                raise ConfigurationError(f"SQLite integrity check failed for {path}")
            foreign_keys = connection.execute("PRAGMA foreign_key_check").fetchall()
            if foreign_keys:
                raise ConfigurationError(f"SQLite foreign key check failed for {path}")
    except sqlite3.Error as exc:
        raise ConfigurationError(f"Invalid SQLite database {path}: {exc}") from exc


def alembic_revision(path: Path) -> str | None:
    with closing(read_only_connection(path)) as connection:
        table = connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='alembic_version'"
        ).fetchone()
        if table is None:
            return None
        row = connection.execute("SELECT version_num FROM alembic_version").fetchone()
        return str(row[0]) if row else None


def atomic_json(path: Path, value: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(value, handle, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_name, path)
    except BaseException:
        try:
            os.unlink(temporary_name)
        except FileNotFoundError:
            pass
        raise


def create_backup(
    database: Path,
    output: Path,
    manifest_path: Path | None = None,
) -> BackupResult:
    manifest = manifest_path or Path(str(output) + ".manifest.json")
    if output.exists() or manifest.exists():
        raise ConfigurationError("Backup output and manifest must not already exist")
    validate_sqlite(database)
    output.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(dir=output.parent)
    os.close(descriptor)
    snapshot_at = utc_timestamp()
    try:
        with closing(read_only_connection(database)) as source:
            target = sqlite3.connect(temporary_name, isolation_level=None)
            try:
                source.backup(target)
            finally:
                target.close()
        validate_sqlite(Path(temporary_name))
        os.replace(temporary_name, output)
    except sqlite3.Error as exc:
        raise ConfigurationError(f"SQLite backup failed: {exc}") from exc
    finally:
        try:
            os.unlink(temporary_name)
        except FileNotFoundError:
            pass
    completed_at = utc_timestamp()
    digest = file_sha256(output)
    revision = alembic_revision(output)
    atomic_json(
        manifest,
        {
            "schema_version": "saas-sqlite-backup-v1",
            "application_version": __version__,
            "alembic_revision": revision,
            "database_filename": database.name,
            "snapshot_at": snapshot_at,
            "completed_at": completed_at,
            "backup_bytes": output.stat().st_size,
            "backup_sha256": digest,
            "integrity_check": "ok",
            "foreign_key_check": "ok",
        },
    )
    return BackupResult(output, manifest, snapshot_at, completed_at, digest)


def restore_backup(backup: Path, database: Path, replace: bool = False) -> RestoreResult:
    if database.exists() and not replace:
        raise ConfigurationError("Restore destination exists; pass --replace to overwrite it")
    if backup.resolve() == database.resolve():
        raise ConfigurationError("Backup and restore destination must be different files")
    validate_sqlite(backup)
    database.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(dir=database.parent)
    os.close(descriptor)
    try:
        shutil.copyfile(backup, temporary_name)
        validate_sqlite(Path(temporary_name))
        os.replace(temporary_name, database)
    finally:
        try:
            os.unlink(temporary_name)
        except FileNotFoundError:
            pass
    digest = file_sha256(database)
    if digest != file_sha256(backup):
        raise ConfigurationError("Restored database hash differs from the backup")
    return RestoreResult(database, utc_timestamp(), digest)
