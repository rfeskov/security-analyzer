from __future__ import annotations

import csv
import socket

import pytest
from textual.widgets import DataTable, Static

from observatory.query.errors import ReportLookupError
from observatory.repositories.http import HttpReportRepository
from observatory.repositories.local import LocalReportRepository
from observatory.tui.app import ObservatoryApp, ProjectScreen, VulnerabilityScreen

pytestmark = pytest.mark.anyio


async def test_local_and_remote_repositories_have_identical_content(running_api):
    config, base_url = running_api
    local = LocalReportRepository(config)
    remote = HttpReportRepository(base_url)
    try:
        assert local.list_snapshots() == remote.list_snapshots()
        run_id = local.get_snapshot("latest").run_id
        assert local.get_snapshot(run_id) == remote.get_snapshot(run_id)
        assert local.get_manifest(run_id) == remote.get_manifest(run_id)
        assert local.get_overview(run_id) == remote.get_overview(run_id)
        assert local.list_projects(run_id) == remote.list_projects(run_id)
        assert local.get_project(run_id, "demo") == remote.get_project(run_id, "demo")
        assert local.list_vulnerabilities(run_id, "demo") == remote.list_vulnerabilities(
            run_id, "demo"
        )
        assert local.get_vulnerability(run_id, "CVE-2024-0001") == remote.get_vulnerability(
            run_id, "CVE-2024-0001"
        )
        assert local.get_validation(run_id) == remote.get_validation(run_id)
        assert local.list_exclusions(run_id) == remote.list_exclusions(run_id)
        assert local.export_observations_csv(run_id) == remote.export_observations_csv(run_id)
    finally:
        remote.close()


async def test_remote_tui_navigation_and_csv_export(running_api, tmp_path):
    _, base_url = running_api
    repository = HttpReportRepository(base_url)
    app = ObservatoryApp(repository, tmp_path)
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        assert app.snapshot is not None
        app.query_one("#overview-projects", DataTable).focus()
        await pilot.press("enter")
        await pilot.pause()
        assert isinstance(app.screen, ProjectScreen)
        await pilot.press("enter")
        await pilot.pause()
        assert isinstance(app.screen, VulnerabilityScreen)
        status = str(app.screen.query_one("#vulnerability-status", Static).render())
        assert "CVE-2024-0001" in status
        assert "За 2 ч до публикации GHSA" in status
        await pilot.press("q")
        await pilot.pause()
        await pilot.press("q")
        await pilot.pause()
        await pilot.press("x")
        with (tmp_path / "tui-observations.csv").open(newline="", encoding="utf-8") as handle:
            assert len(list(csv.DictReader(handle))) == 4
    repository.close()


async def test_unavailable_remote_api_shows_readable_error(tmp_path):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    repository = HttpReportRepository(
        f"http://127.0.0.1:{port}",
        retry_attempts=1,
        timeout_seconds=0.2,
    )
    app = ObservatoryApp(repository, tmp_path)
    async with app.run_test(size=(100, 30)) as pilot:
        await pilot.pause()
        content = str(app.query_one("#overview-summary", Static).render())
        assert "Ошибка загрузки" in content
        assert "Cannot reach remote API" in content
        with pytest.raises(ReportLookupError) as error:
            repository.get_snapshot("latest")
        assert error.value.code == "remote_unavailable"
    repository.close()
