from __future__ import annotations

import json

import pandas as pd
from tests.conftest import loaded_seeded_config
from typer.testing import CliRunner

from observatory.cli import app
from observatory.storage.database import session_scope
from observatory.storage.models import FixObservation, ProjectWindow


def test_offline_pipeline_is_reproducible(tmp_path):
    config, config_path = loaded_seeded_config(tmp_path)
    runner = CliRunner()
    build = runner.invoke(app, ["build", "--config", str(config_path)])
    assert build.exit_code == 0, build.output

    with session_scope(config.database) as session:
        observations = {row.vulnerability_id: row for row in session.query(FixObservation).all()}
        assert observations["CVE-2024-0001"].classification == "fix_before_publication"
        assert observations["CVE-2024-0001"].signed_release_delta_seconds == -7200
        assert observations["CVE-2024-0002"].classification == "fix_after_publication"
        assert observations["CVE-2024-0002"].signed_release_delta_seconds == 172800
        assert observations["CVE-2024-0003"].censored is True
        assert observations["CVE-2024-0004"].classification == "fixed_release_time_unknown"
        assert observations["CVE-2024-0004"].censored is None
        windows = session.query(ProjectWindow).all()
        assert len(windows) == 4
        for window in windows:
            assert window.commit_count == 4
            assert window.active_contributors == 3
            assert window.hhi == 0.375
            assert window.top_1_share == 0.5
            assert window.contributors_to_50pct == 1

    validate = runner.invoke(app, ["validate", "--config", str(config_path)])
    assert validate.exit_code == 0, validate.output
    report = runner.invoke(app, ["report", "--config", str(config_path)])
    assert report.exit_code == 0, report.output
    document = json.loads((config.reports_dir / "profile.json").read_text())
    project = document["projects"][0]
    assert project["coverage"]["vulnerabilities"] == 4
    assert project["coverage"]["right_censored"] == 1
    assert len(project["vulnerabilities"][0]["evidence"]) >= 3
    assert all(
        evidence["raw_storage_path"]
        for vulnerability in project["vulnerabilities"]
        for evidence in vulnerability["evidence"]
    )

    first = {
        name: pd.read_parquet(config.processed_dir / f"{name}.parquet")
        for name in ["fix_observations", "project_windows", "commits"]
    }
    rebuild = runner.invoke(app, ["build", "--config", str(config_path)])
    assert rebuild.exit_code == 0, rebuild.output
    for name, expected in first.items():
        actual = pd.read_parquet(config.processed_dir / f"{name}.parquet")
        pd.testing.assert_frame_equal(actual, expected)

    manifest = json.loads((config.processed_dir / "dataset-manifest.json").read_text())
    assert manifest["observation_count"] == 4
    assert manifest["project_window_count"] == 4
    assert manifest["files"]["commits"]["rows"] == 6
