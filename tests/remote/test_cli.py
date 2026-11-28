from __future__ import annotations

from click import unstyle
from tests.conftest import write_study_config
from typer.testing import CliRunner

from observatory.cli import app


def test_tui_cli_requires_exactly_one_source(tmp_path):
    runner = CliRunner()
    neither = runner.invoke(app, ["tui"])
    assert neither.exit_code == 1
    assert "exactly one" in neither.output
    config = write_study_config(tmp_path, "https://example.invalid/demo")
    both = runner.invoke(
        app,
        ["tui", "--config", str(config), "--api", "http://127.0.0.1:8000"],
    )
    assert both.exit_code == 1
    assert "exactly one" in both.output


def test_tui_cli_help_documents_remote_api():
    result = CliRunner().invoke(app, ["tui", "--help"])
    assert result.exit_code == 0
    output = unstyle(result.output)
    assert "--api" in output
    assert "--export-dir" in output
