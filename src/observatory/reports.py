from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from observatory.config import LoadedConfig
from observatory.errors import SnapshotError
from observatory.query.service import ReportQueryService


@dataclass(frozen=True)
class ReportResult:
    path: Path
    projects: int
    observations: int


def generate_report(config: LoadedConfig, output: Path | None = None) -> ReportResult:
    if not config.database.exists():
        raise SnapshotError(f"Database does not exist: {config.database}; run obs build first")
    document = ReportQueryService(config).profile_document()
    destination = output or config.reports_dir / "profile.json"
    if not destination.is_absolute():
        destination = config.root / destination
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps(document, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    projects = document["projects"]
    observations = sum(len(project["vulnerabilities"]) for project in projects)
    return ReportResult(destination, len(projects), observations)
