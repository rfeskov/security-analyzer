from __future__ import annotations

import csv
import os
import subprocess
from pathlib import Path

import respx
from tests.conftest import advisory, osv, release, seed_snapshot, write_study_config

from observatory.build import build_study
from observatory.collectors.pipeline import collect_study
from observatory.config import load_config
from observatory.storage.database import session_scope
from observatory.storage.models import Commit, Exclusion, FixObservation, ProjectWindow


def _git(repo: Path, *args: str, env: dict[str, str] | None = None) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, env=env)


def _commit(repo: Path, name: str, email: str, date: str, content: str) -> None:
    (repo / "history.txt").write_text(content)
    _git(repo, "add", "history.txt")
    environment = os.environ.copy()
    environment.update(
        {
            "GIT_AUTHOR_NAME": name,
            "GIT_AUTHOR_EMAIL": email,
            "GIT_AUTHOR_DATE": date,
            "GIT_COMMITTER_NAME": name,
            "GIT_COMMITTER_EMAIL": email,
            "GIT_COMMITTER_DATE": date,
        }
    )
    _git(repo, "commit", "-m", content, env=environment)


def _make_repository(path: Path) -> Path:
    path.mkdir()
    subprocess.run(["git", "init", "-b", "main", str(path)], check=True, capture_output=True)
    _commit(path, "Alice", "alice@example.com", "2024-01-01T10:00:00Z", "one")
    _commit(path, "Alice", "alice@example.com", "2024-02-01T10:00:00Z", "two")
    _commit(path, "Bob", "bob@example.com", "2024-03-01T10:00:00Z", "three")
    _commit(path, "Carol", "carol@example.com", "2024-04-01T10:00:00Z", "four")
    return path


def _set_mapping_status(config_path: Path, status: str) -> None:
    sample_path = config_path.with_name("sample.csv")
    with sample_path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        fields = reader.fieldnames
        rows = list(reader)
    assert fields is not None
    rows[0]["mapping_status"] = status
    with sample_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


@respx.mock(assert_all_called=True)
def test_collect_build_and_resume_with_mocked_apis(tmp_path, respx_mock):
    repository = _make_repository(tmp_path / "source")
    config_path = write_study_config(tmp_path, str(repository), ["GHSA-PRE-0001"])
    config = load_config(config_path)
    ghsa = advisory("GHSA-PRE-0001", "CVE-2024-0001", "1.0.1")
    osv_record = osv("GHSA-PRE-0001", "CVE-2024-0001", "1.0.1")
    release_record = release("1.0.1", "2024-06-01T10:00:00Z")
    ghsa_route = respx_mock.get("https://api.github.com/advisories/GHSA-PRE-0001").respond(
        json=ghsa
    )
    osv_route = respx_mock.get("https://api.osv.dev/v1/vulns/GHSA-PRE-0001").respond(
        json=osv_record
    )
    release_route = respx_mock.get(
        "https://api.deps.dev/v3/systems/pypi/packages/demo/versions/1.0.1"
    ).respond(json=release_record)

    summary = collect_study(config)
    assert summary.advisories == 1
    assert summary.releases == 1
    assert ghsa_route.call_count == 1
    assert osv_route.call_count == 1
    assert release_route.call_count == 1

    result = build_study(config)
    assert result.observations == 1
    with session_scope(config.database) as session:
        observation = session.query(FixObservation).one()
        assert observation.classification == "fix_before_publication"
        window = session.query(ProjectWindow).one()
        assert window.commit_count == 4
        assert window.hhi == 0.375

    resumed = collect_study(config, resume=True)
    assert resumed.run_id == summary.run_id
    assert ghsa_route.call_count == 1
    assert osv_route.call_count == 1
    assert release_route.call_count == 1


@respx.mock(assert_all_called=True)
def test_repository_conflict_skips_git_but_preserves_remediation(tmp_path, respx_mock):
    config_path = write_study_config(
        tmp_path,
        str(tmp_path / "repository-must-not-be-cloned"),
        ["GHSA-PRE-0001"],
    )
    _set_mapping_status(config_path, "registry_disagreement")
    config = load_config(config_path)
    respx_mock.get("https://api.github.com/advisories/GHSA-PRE-0001").respond(
        json=advisory("GHSA-PRE-0001", "CVE-2024-0001", "1.0.1")
    )
    respx_mock.get("https://api.osv.dev/v1/vulns/GHSA-PRE-0001").respond(
        json=osv("GHSA-PRE-0001", "CVE-2024-0001", "1.0.1")
    )
    respx_mock.get("https://api.deps.dev/v3/systems/pypi/packages/demo/versions/1.0.1").respond(
        json=release("1.0.1", "2024-06-01T10:00:00Z")
    )

    summary = collect_study(config)
    assert summary.advisories == 1
    assert summary.releases == 1
    assert summary.repository_exclusions == 1
    assert not config.git_dir.exists()

    result = build_study(config)
    assert result.observations == 1
    assert result.windows == 0
    with session_scope(config.database) as session:
        observation = session.query(FixObservation).one()
        assert observation.classification == "fix_before_publication"
        exclusion = session.query(Exclusion).filter_by(entity_type="project_window").one()
        assert exclusion.reason_code == "ambiguous_repository_mapping"
        assert "registry_disagreement" in exclusion.reason_detail


def test_build_ignores_legacy_git_history_when_repository_is_in_conflict(tmp_path):
    config_path = write_study_config(tmp_path, "https://example.invalid/demo")
    _set_mapping_status(config_path, "registry_disagreement")
    config = load_config(config_path)
    seed_snapshot(config)

    result = build_study(config)
    assert result.observations == 4
    assert result.windows == 0
    with session_scope(config.database) as session:
        assert session.query(Commit).count() == 0
        exclusions = session.query(Exclusion).filter_by(
            entity_type="project_window",
            reason_code="ambiguous_repository_mapping",
        )
        assert exclusions.count() == 4
