from __future__ import annotations

import csv

import pytest
from tests.conftest import loaded_seeded_config
from textual.widgets import DataTable, Input, Static, TabbedContent

from observatory.build import build_study
from observatory.collectors.http import HttpClient
from observatory.repositories.local import LocalReportRepository
from observatory.tui.app import ObservatoryApp, ProjectScreen, VulnerabilityScreen

pytestmark = pytest.mark.anyio


def make_app(tmp_path):
    config, _ = loaded_seeded_config(tmp_path)
    build_study(config)
    return ObservatoryApp(LocalReportRepository(config), config.reports_dir), config


async def test_project_vulnerability_evidence_and_csv_export(tmp_path):
    app, config = make_app(tmp_path)
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        assert app.snapshot is not None
        assert app.query_one("#overview-projects", DataTable).row_count == 1
        overview_table = app.query_one("#overview-projects", DataTable)
        overview_table.focus()
        await pilot.press("enter")
        await pilot.pause()
        assert isinstance(app.screen, ProjectScreen)
        assert "demo" in str(app.screen.query_one("#project-summary", Static).render())

        await pilot.press("enter")
        await pilot.pause()
        assert isinstance(app.screen, VulnerabilityScreen)
        status = str(app.screen.query_one("#vulnerability-status", Static).render())
        assert "CVE-2024-0001" in status
        assert "Исправление было доступно до публикации" in status
        assert "За 2 ч до публикации GHSA" in status

        await pilot.press("e")
        assert app.screen.query_one("#evidence-table", DataTable).has_focus
        await pilot.press("q")
        await pilot.pause()
        assert isinstance(app.screen, ProjectScreen)
        await pilot.press("q")
        await pilot.pause()
        assert not isinstance(app.screen, (ProjectScreen, VulnerabilityScreen))

        await pilot.press("x")
        path = config.reports_dir / "tui-observations.csv"
        assert path.exists()
        with path.open(newline="", encoding="utf-8") as handle:
            assert len(list(csv.DictReader(handle))) == 4


async def test_search_validation_and_snapshot_switch(tmp_path):
    app, _ = make_app(tmp_path)
    async with app.run_test(size=(110, 35)) as pilot:
        await pilot.pause()
        await pilot.press("/")
        search = app.query_one("#project-search", Input)
        assert search.has_focus
        search.value = "no-such-project"
        await pilot.press("enter")
        await pilot.pause()
        assert app.query_one("#project-table", DataTable).row_count == 0
        assert "0" in str(app.query_one("#projects-summary", Static).render())

        search.value = "demo"
        await pilot.press("enter")
        await pilot.pause()
        assert app.query_one("#project-table", DataTable).row_count == 1
        app.query_one("#project-table", DataTable).focus()
        await pilot.press("v")
        assert app.query_one("#main-tabs", TabbedContent).active == "validation"
        assert app.query_one("#validation-table", DataTable).row_count >= 1
        run_id = app.snapshot.run_id
        await pilot.press("s")
        assert app.snapshot.run_id == run_id


async def test_narrow_terminal_does_not_use_network(tmp_path, monkeypatch):
    def fail_network(*args, **kwargs):
        raise AssertionError("Local TUI attempted a network request")

    monkeypatch.setattr(HttpClient, "get", fail_network)
    app, _ = make_app(tmp_path)
    async with app.run_test(size=(60, 20)) as pilot:
        await pilot.pause()
        assert app.snapshot is not None
        assert app.query_one("#overview-projects", DataTable).row_count == 1
        app.query_one("#overview-projects", DataTable).focus()
        await pilot.press("enter")
        await pilot.pause()
        assert isinstance(app.screen, ProjectScreen)
        await pilot.press("enter")
        await pilot.pause()
        assert isinstance(app.screen, VulnerabilityScreen)
        assert "Исправление" in str(app.screen.query_one("#vulnerability-status", Static).render())
