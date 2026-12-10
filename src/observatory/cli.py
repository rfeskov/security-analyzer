from __future__ import annotations

import os
from pathlib import Path
from typing import Annotated

import typer

from observatory.build import build_study
from observatory.collectors.pipeline import collect_study
from observatory.config import load_config
from observatory.errors import ConfigurationError, ObservatoryError
from observatory.reports import generate_report
from observatory.validation import validate_study

app = typer.Typer(
    name="obs",
    help="Reproducible OSS maintenance and vulnerability remediation measurements.",
    no_args_is_help=True,
)


def _fail(exc: ObservatoryError) -> typer.Exit:
    typer.secho(f"Error: {exc}", err=True, fg=typer.colors.RED)
    return typer.Exit(code=1)


@app.command()
def collect(
    config: Annotated[Path, typer.Option("--config", "-c", exists=True, dir_okay=False)],
    resume: Annotated[
        bool, typer.Option("--resume", help="Resume the latest partial snapshot")
    ] = False,
) -> None:
    try:
        loaded = load_config(config)
        summary = collect_study(loaded, resume=resume or loaded.data.collection.resume)
    except ObservatoryError as exc:
        raise _fail(exc) from exc
    typer.echo(
        f"Snapshot {summary.run_id}: {summary.advisories} advisories, "
        f"{summary.releases} fixed release candidates"
    )
    if summary.repository_exclusions:
        typer.echo(
            f"Git collection skipped for {summary.repository_exclusions} project(s) "
            "pending repository adjudication"
        )


@app.command()
def build(
    config: Annotated[Path, typer.Option("--config", "-c", exists=True, dir_okay=False)],
) -> None:
    try:
        result = build_study(load_config(config))
    except ObservatoryError as exc:
        raise _fail(exc) from exc
    typer.echo(
        f"Built snapshot {result.run_id}: {result.projects} projects, "
        f"{result.vulnerabilities} vulnerabilities, {result.observations} observations, "
        f"{result.windows} windows"
    )
    typer.echo(f"Manifest: {result.manifest_path}")


@app.command()
def validate(
    config: Annotated[Path, typer.Option("--config", "-c", exists=True, dir_okay=False)],
) -> None:
    try:
        result = validate_study(load_config(config))
    except ObservatoryError as exc:
        raise _fail(exc) from exc
    typer.echo(
        f"Validation: {result.errors} errors, {result.warnings} warnings; report: {result.path}"
    )
    if result.errors:
        raise typer.Exit(code=1)


@app.command()
def report(
    config: Annotated[Path, typer.Option("--config", "-c", exists=True, dir_okay=False)],
    output: Annotated[Path | None, typer.Option("--output", "-o", dir_okay=False)] = None,
) -> None:
    try:
        result = generate_report(load_config(config), output)
    except ObservatoryError as exc:
        raise _fail(exc) from exc
    typer.echo(
        f"Report: {result.path} ({result.projects} projects, {result.observations} observations)"
    )


@app.command("review")
def review_workbook(
    workbook: Annotated[
        str,
        typer.Argument(help="repository, fix-mapping, fix-omission or cross-ecosystem"),
    ],
    directory: Annotated[
        Path,
        typer.Option("--directory", file_okay=False, help="Validation workbook directory"),
    ] = Path("data/pilot/validation"),
    reviewer_id: Annotated[
        str,
        typer.Option("--reviewer-id", help="Reviewer ID stored with each saved decision"),
    ] = "reviewer-01",
) -> None:
    from observatory.review.app import run_review

    try:
        run_review(workbook, directory, reviewer_id)
    except ObservatoryError as exc:
        raise _fail(exc) from exc


@app.command()
def graph(
    package: Annotated[
        str,
        typer.Option(
            "--package", help="Exact PyPI package URL, for example pkg:pypi/django@5.2.16"
        ),
    ],
    raw_dir: Annotated[Path, typer.Option("--raw-dir", file_okay=False)] = Path("data/graph/raw"),
    output: Annotated[Path | None, typer.Option("--output", "-o", dir_okay=False)] = None,
    run_id: Annotated[
        str | None,
        typer.Option("--run-id", help="Rebuild without network from this snapshot, or 'latest'"),
    ] = None,
    resume: Annotated[
        bool, typer.Option("--resume", help="Resume the latest graph snapshot")
    ] = False,
) -> None:
    from observatory.dependency_graph import generate_dependency_graph

    try:
        result = generate_dependency_graph(package, raw_dir, output, run_id, resume)
    except ObservatoryError as exc:
        raise _fail(exc) from exc
    typer.echo(
        f"Graph snapshot {result.run_id}: {result.nodes} nodes, "
        f"{result.root_advisories} root advisories, "
        f"{result.dependency_advisories} dependency advisories"
    )
    typer.echo(f"Status: {'complete' if result.complete else 'partial; inspect report errors'}")
    typer.echo(f"Report: {result.path}")


@app.command("saas-init")
def saas_init_command(
    database: Annotated[
        Path,
        typer.Option("--database", dir_okay=False, help="SaaS SQLite database path"),
    ] = Path("data/saas/saas.sqlite"),
) -> None:
    from observatory.saas.database import initialize_saas

    initialize_saas(database)
    typer.echo(f"Initialized SaaS database: {database}")
    typer.echo("Synthetic tenants: tenant-a (Community) and tenant-b (Team)")


@app.command("saas-backup")
def saas_backup_command(
    output: Annotated[
        Path,
        typer.Option("--output", dir_okay=False, help="New SQLite backup file"),
    ],
    database: Annotated[
        Path,
        typer.Option("--database", dir_okay=False, help="SaaS SQLite database path"),
    ] = Path("data/saas/saas.sqlite"),
    manifest: Annotated[
        Path | None,
        typer.Option("--manifest", dir_okay=False, help="Backup manifest path"),
    ] = None,
) -> None:
    from observatory.saas.backup import create_backup

    try:
        result = create_backup(database, output, manifest)
    except ObservatoryError as exc:
        raise _fail(exc) from exc
    typer.echo(f"Backup: {result.output}")
    typer.echo(f"Manifest: {result.manifest}")
    typer.echo(f"Snapshot: {result.snapshot_at}")
    typer.echo(f"SHA-256: {result.sha256}")


@app.command("saas-restore")
def saas_restore_command(
    backup: Annotated[
        Path,
        typer.Option("--backup", exists=True, dir_okay=False, help="SQLite backup file"),
    ],
    database: Annotated[
        Path,
        typer.Option("--database", dir_okay=False, help="SaaS SQLite database path"),
    ] = Path("data/saas/saas.sqlite"),
    replace: Annotated[
        bool,
        typer.Option("--replace", help="Replace an existing destination database"),
    ] = False,
) -> None:
    from observatory.saas.backup import restore_backup

    try:
        result = restore_backup(backup, database, replace=replace)
    except ObservatoryError as exc:
        raise _fail(exc) from exc
    typer.echo(f"Restored: {result.database}")
    typer.echo(f"Restored at: {result.restored_at}")
    typer.echo(f"SHA-256: {result.sha256}")


@app.command("saas")
def saas_server(
    database: Annotated[
        Path,
        typer.Option("--database", dir_okay=False, help="SaaS SQLite database path"),
    ] = Path("data/saas/saas.sqlite"),
    host: Annotated[str, typer.Option("--host")] = "127.0.0.1",
    port: Annotated[int, typer.Option("--port", min=1, max=65535)] = 8000,
    initialize: Annotated[
        bool,
        typer.Option("--initialize/--no-initialize", help="Migrate and seed before serving"),
    ] = True,
) -> None:
    if initialize:
        from observatory.saas.database import initialize_saas

        initialize_saas(database)
    import uvicorn

    from observatory.saas.api import create_saas_app

    uvicorn.run(create_saas_app(database), host=host, port=port, log_level="info")


@app.command()
def web(
    config: Annotated[Path, typer.Option("--config", "-c", exists=True, dir_okay=False)],
    host: Annotated[str, typer.Option("--host")] = "127.0.0.1",
    port: Annotated[int, typer.Option("--port", min=1, max=65535)] = 8000,
) -> None:
    try:
        loaded = load_config(config)
    except ObservatoryError as exc:
        raise _fail(exc) from exc
    import uvicorn

    from observatory.api.app import create_app

    uvicorn.run(create_app(loaded), host=host, port=port, log_level="info")


@app.command()
def tui(
    config: Annotated[
        Path | None, typer.Option("--config", "-c", exists=True, dir_okay=False)
    ] = None,
    api: Annotated[str | None, typer.Option("--api", help="Remote Observatory API URL")] = None,
    run_id: Annotated[str, typer.Option("--snapshot", "--run-id")] = "latest",
    export_dir: Annotated[Path | None, typer.Option("--export-dir", file_okay=False)] = None,
) -> None:
    try:
        if (config is None) == (api is None):
            raise ConfigurationError("Specify exactly one of --config or --api")
        from observatory.repositories.base import ReportRepository

        repository: ReportRepository
        if api:
            from observatory.repositories.http import HttpReportRepository

            repository = HttpReportRepository(
                api,
                token=os.environ.get("OBSERVATORY_API_TOKEN"),
            )
            destination = export_dir or Path("data/reports")
        else:
            from observatory.repositories.local import LocalReportRepository

            if config is None:
                raise ConfigurationError("Local TUI requires --config")
            loaded = load_config(config)
            repository = LocalReportRepository(loaded)
            destination = export_dir or loaded.reports_dir
    except ObservatoryError as exc:
        raise _fail(exc) from exc
    from observatory.tui.app import ObservatoryApp

    terminal = ObservatoryApp(repository, destination, run_id=run_id)
    try:
        terminal.run()
    finally:
        repository.close()


def main() -> None:
    app()


if __name__ == "__main__":
    main()
