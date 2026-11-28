from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import tomllib
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_EXCLUDED_DIRECTORIES = {
    ".git",
    ".venv",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "__pycache__",
    "build",
    "data",
    "dist",
    "htmlcov",
}


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def source_files(root: Path) -> list[Path]:
    files = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        relative = path.relative_to(root)
        if any(part in _EXCLUDED_DIRECTORIES for part in relative.parts):
            continue
        if _ignored_file(relative.name):
            continue
        files.append(path)
    return sorted(files, key=lambda path: path.relative_to(root).as_posix())


def source_tree_hash(root: Path) -> str:
    digest = hashlib.sha256()
    for path in source_files(root):
        relative = path.relative_to(root).as_posix()
        digest.update(relative.encode())
        digest.update(b"\0")
        digest.update(file_sha256(path).encode())
        digest.update(b"\n")
    return digest.hexdigest()


def create_manifest(root: Path, dist: Path, created_at: datetime | None = None) -> dict[str, Any]:
    pyproject = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    project = pyproject["project"]
    artifacts = {}
    for path in sorted(dist.rglob("*")):
        if not path.is_file() or path.name in {"release-manifest.json", ".gitignore"}:
            continue
        relative = path.relative_to(dist).as_posix()
        artifacts[relative] = {
            "sha256": file_sha256(path),
            "bytes": path.stat().st_size,
        }
    timestamp = (created_at or datetime.now(UTC)).astimezone(UTC)
    return {
        "release_schema_version": 1,
        "project": project["name"],
        "version": project["version"],
        "created_at": timestamp.isoformat(),
        "source_code_commit": os.environ.get("GITHUB_SHA") or None,
        "source_tree_sha256": source_tree_hash(root),
        "python_requires": project["requires-python"],
        "generator": "observatory-release-manifest/1",
        "python_version": platform.python_version(),
        "artifacts": artifacts,
    }


def write_manifest(root: Path, dist: Path) -> Path:
    manifest = create_manifest(root, dist)
    destination = dist / "release-manifest.json"
    destination.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return destination


def _ignored_file(name: str) -> bool:
    return (
        name in {".coverage", ".DS_Store", ".env"}
        or name.endswith(".pyc")
        or (name.startswith(".env.") and name != ".env.example")
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Create a hashed Observatory release manifest")
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--dist", type=Path, default=Path("dist"))
    args = parser.parse_args(argv)
    root = args.root.resolve()
    dist = args.dist if args.dist.is_absolute() else root / args.dist
    path = write_manifest(root, dist)
    print(f"Release manifest: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
