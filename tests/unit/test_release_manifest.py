from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime

from scripts.release_manifest import create_manifest, source_files, source_tree_hash, write_manifest


def project(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "dist").mkdir()
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname="demo"\nversion="1.2.3"\nrequires-python=">=3.12"\n'
    )
    (tmp_path / "src" / "app.py").write_text("value = 1\n")
    (tmp_path / ".env.example").write_text("TOKEN=\n")
    (tmp_path / ".env").write_text("TOKEN=secret\n")
    (tmp_path / "dist" / "demo.whl").write_bytes(b"wheel")
    (tmp_path / "dist" / ".gitignore").write_text("*\n")
    return tmp_path


def test_release_manifest_hashes_artifacts_and_excludes_secrets(tmp_path):
    root = project(tmp_path)
    timestamp = datetime(2026, 1, 1, tzinfo=UTC)
    manifest = create_manifest(root, root / "dist", timestamp)
    assert manifest["project"] == "demo"
    assert manifest["version"] == "1.2.3"
    assert manifest["created_at"] == timestamp.isoformat()
    assert manifest["artifacts"]["demo.whl"]["sha256"] == hashlib.sha256(b"wheel").hexdigest()
    assert ".gitignore" not in manifest["artifacts"]
    paths = [path.relative_to(root).as_posix() for path in source_files(root)]
    assert ".env.example" in paths
    assert ".env" not in paths
    assert "dist/demo.whl" not in paths


def test_source_tree_hash_changes_only_for_source_changes(tmp_path):
    root = project(tmp_path)
    before = source_tree_hash(root)
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "generated.json").write_text("generated")
    assert source_tree_hash(root) == before
    (tmp_path / "src" / "app.py").write_text("value = 2\n")
    assert source_tree_hash(root) != before


def test_write_manifest_does_not_include_itself_as_an_artifact(tmp_path):
    root = project(tmp_path)
    path = write_manifest(root, root / "dist")
    document = json.loads(path.read_text())
    assert "release-manifest.json" not in document["artifacts"]
    assert document["release_schema_version"] == 1
