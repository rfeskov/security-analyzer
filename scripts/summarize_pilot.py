from __future__ import annotations

import argparse
import json
import statistics
from collections import Counter
from pathlib import Path
from typing import Any

from observatory.config import LoadedConfig, load_config
from observatory.storage.database import session_scope
from observatory.storage.models import (
    Exclusion,
    FixObservation,
    Project,
    ProjectWindow,
    Vulnerability,
)
from observatory.storage.raw import latest_snapshot


def summarize(config: LoadedConfig) -> dict[str, Any]:
    run_id, raw_entries = latest_snapshot(config.raw_dir, verify=False)
    with session_scope(config.database, read_only=True) as session:
        projects = session.query(Project).order_by(Project.id).all()
        observations = session.query(FixObservation).all()
        windows = session.query(ProjectWindow).all()
        exclusions = session.query(Exclusion).all()
        vulnerability_count = session.query(Vulnerability).count()
        project_summaries = []
        for project in projects:
            project_observations = [row for row in observations if row.project_id == project.id]
            project_windows = [row for row in windows if row.project_id == project.id]
            latest_window = max(project_windows, key=lambda row: row.window_end, default=None)
            project_summaries.append(
                {
                    "project_id": project.id,
                    "package_purl": project.package_purl,
                    "mapping_status": project.mapping_status,
                    "observations": len(project_observations),
                    "maintenance_windows": len(project_windows),
                    "latest_hhi": latest_window.hhi if latest_window else None,
                    "latest_top_1_share": latest_window.top_1_share if latest_window else None,
                }
            )
        hhi_values = [row.hhi for row in windows if row.hhi is not None]
        raw_status_counts = Counter(
            f"{entry.record_type}:{entry.http_status}" for entry in raw_entries
        )
        return {
            "schema_version": 1,
            "run_id": run_id,
            "sample_size": len(projects),
            "canonical_vulnerabilities": vulnerability_count,
            "observations": len(observations),
            "maintenance_windows": len(windows),
            "classification_counts": dict(
                sorted(Counter(row.classification for row in observations).items())
            ),
            "patch_available_at_publication": {
                "true": sum(row.patch_available_at_publication is True for row in observations),
                "false": sum(row.patch_available_at_publication is False for row in observations),
                "unknown": sum(row.patch_available_at_publication is None for row in observations),
            },
            "censored_observations": sum(row.censored is True for row in observations),
            "fixed_release_timestamp_present": sum(
                row.fixed_release_at is not None for row in observations
            ),
            "projects_with_zero_observations": sum(
                not any(row.project_id == project.id for row in observations)
                for project in projects
            ),
            "mapping_status_counts": dict(
                sorted(Counter(project.mapping_status for project in projects).items())
            ),
            "exclusion_counts": dict(
                sorted(Counter(row.reason_code for row in exclusions).items())
            ),
            "raw_status_counts": dict(sorted(raw_status_counts.items())),
            "hhi_across_windows": {
                "count": len(hhi_values),
                "minimum": min(hhi_values) if hhi_values else None,
                "median": statistics.median(hhi_values) if hhi_values else None,
                "maximum": max(hhi_values) if hhi_values else None,
            },
            "projects": project_summaries,
            "limitations": [
                "Exploratory deterministic pilot, not a representative estimate for all PyPI.",
                "All repository mappings require manual validation before confirmatory analysis.",
                "Repeated vulnerabilities within projects are not independent observations.",
            ],
        }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Summarize pilot coverage without hypothesis testing"
    )
    parser.add_argument("--config", type=Path, default=Path("configs/pypi-pilot-study.yaml"))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    config = load_config(args.config)
    document = summarize(config)
    destination = args.output or config.reports_dir / "coverage-summary.json"
    if not destination.is_absolute():
        destination = config.root / destination
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Coverage summary: {destination}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
