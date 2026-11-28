from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from rich.text import Text
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, VerticalScroll
from textual.screen import Screen
from textual.widgets import (
    Button,
    DataTable,
    Footer,
    Header,
    Input,
    Select,
    Static,
    TabbedContent,
    TabPane,
)

from observatory.errors import SnapshotError
from observatory.presentation.dto import (
    SnapshotSummary,
    VulnerabilityDetails,
)
from observatory.query.errors import ReportLookupError
from observatory.repositories.base import ReportRepository

_CLASSIFICATIONS = [
    ("Все классы", ""),
    ("До публикации", "fix_before_publication"),
    ("В момент публикации", "fix_at_publication"),
    ("После публикации", "fix_after_publication"),
    ("Нет исправления", "no_fixed_release_observed"),
    ("Дата неизвестна", "fixed_release_time_unknown"),
]


class ProjectScreen(Screen):
    BINDINGS = [Binding("escape", "app.pop_screen", "Назад")]

    def __init__(
        self,
        repository: ReportRepository,
        snapshot: SnapshotSummary,
        project_id: str,
    ) -> None:
        super().__init__()
        self.repository = repository
        self.snapshot = snapshot
        self.project_id = project_id
        self.project = repository.get_project(snapshot.run_id, project_id)

    def compose(self) -> ComposeResult:
        project = self.project
        summary = Text(
            f"{project.project_id}\n"
            f"{project.package_purl} · {project.repository_url}\n"
            f"Repository mapping: {project.repository_mapping.status} "
            f"({project.repository_mapping.method})\n"
            f"Уязвимости: {project.coverage.vulnerabilities} · "
            f"Исправления при публикации: {project.coverage.patch_available_at_publication} · "
            f"Censored: {project.coverage.right_censored}\n"
            f"HHI: {_value(project.latest_hhi)} · Top-1: {_percent(project.latest_top_1_share)}"
        )
        yield Header()
        with VerticalScroll(id="project-scroll"):
            yield Static(summary, id="project-summary", classes="detail-summary")
            yield Static("Уязвимости проекта", classes="section-title")
            table: DataTable[Any] = DataTable(id="project-vulnerabilities")
            table.cursor_type = "row"
            table.add_columns("Уязвимость", "Статус", "Fixed", "HHI", "Commits")
            for vulnerability in project.vulnerabilities:
                fix = vulnerability.fix_observation
                window = vulnerability.maintenance_window
                table.add_row(
                    vulnerability.vulnerability_id,
                    fix.display_status,
                    fix.fixed_version or "Нет данных",
                    _value(window.hhi) if window else "Нет данных",
                    str(window.commit_count) if window else "Нет данных",
                    key=vulnerability.vulnerability_id,
                )
            yield table
            yield Static(
                "Enter — открыть уязвимость · q/Esc — назад · v — validation",
                classes="help-text",
            )
        yield Footer()

    def on_mount(self) -> None:
        self.title = self.project_id
        self.query_one("#project-vulnerabilities", DataTable).focus()

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        vulnerability_id = str(event.row_key.value)
        try:
            self.app.push_screen(
                VulnerabilityScreen(
                    self.repository,
                    self.snapshot,
                    self.project_id,
                    vulnerability_id,
                )
            )
        except (ReportLookupError, SnapshotError) as exc:
            self.app.notify(str(exc), title="Не удалось открыть уязвимость", severity="error")


class VulnerabilityScreen(Screen):
    BINDINGS = [
        Binding("escape", "app.pop_screen", "Назад"),
        Binding("e", "evidence", "Evidence"),
    ]

    def __init__(
        self,
        repository: ReportRepository,
        snapshot: SnapshotSummary,
        project_id: str,
        vulnerability_id: str,
    ) -> None:
        super().__init__()
        self.repository = repository
        self.snapshot = snapshot
        self.project_id = project_id
        self.vulnerability_id = vulnerability_id
        self.vulnerability = repository.get_vulnerability(
            snapshot.run_id,
            vulnerability_id,
            project_id=project_id,
        )

    def compose(self) -> ComposeResult:
        vulnerability = self.vulnerability
        fix = vulnerability.fix_observation
        yield Header()
        with VerticalScroll(id="vulnerability-scroll"):
            yield Static(
                Text(
                    f"{vulnerability.vulnerability_id}\n"
                    f"{fix.display_status}\n{fix.display_delta}\n"
                    f"Fixed version: {fix.fixed_version or 'Нет данных'} · "
                    f"Signed delta: {_value(fix.signed_release_delta_seconds)} сек.\n"
                    f"Aliases: {', '.join(vulnerability.aliases)}"
                ),
                id="vulnerability-status",
                classes="detail-summary",
            )
            yield Static("Timeline", classes="section-title")
            timeline: DataTable[Any] = DataTable(id="vulnerability-timeline")
            timeline.add_columns("Событие", "Версия", "Время UTC")
            for event in _timeline_events(vulnerability):
                timeline.add_row(event["label"], event["version"] or "", _date(event["at"]))
            yield timeline

            window = vulnerability.maintenance_window
            maintenance = Text("Maintenance window не рассчитано")
            if window:
                maintenance = Text(
                    f"Commits: {window.commit_count} · "
                    f"Active identities: {window.active_contributors}\n"
                    f"HHI: {_value(window.hhi)} · Top-1: {_percent(window.top_1_share)} · "
                    f"Top-5: {_percent(window.top_5_share)} · "
                    f"Contributors-to-50%: {_value(window.contributors_to_50pct)}\n"
                    f"Window: {_date(window.window_start)} — {_date(window.window_end)}\n"
                    f"{window.metric_notice}"
                )
            yield Static("Maintenance window", classes="section-title")
            yield Static(maintenance, id="maintenance-summary", classes="detail-summary")

            yield Static("Affected ranges", classes="section-title")
            ranges: DataTable[Any] = DataTable(id="affected-ranges")
            ranges.add_columns("Источник", "Introduced", "Fixed", "Range")
            for range_value in vulnerability.affected_ranges:
                ranges.add_row(
                    range_value.source,
                    range_value.introduced or "Нет данных",
                    range_value.fixed_version or "Нет данных",
                    range_value.vulnerable_version_range or "Нет данных",
                )
            yield ranges

            yield Static("Evidence", classes="section-title")
            evidence: DataTable[Any] = DataTable(id="evidence-table")
            evidence.add_columns("Источник", "Raw path", "Validation")
            for evidence_value in vulnerability.evidence:
                evidence.add_row(
                    evidence_value.source_url,
                    evidence_value.raw_storage_path or "Нет данных",
                    evidence_value.validation_status,
                )
            yield evidence
            yield Static("e — evidence · q/Esc — назад", classes="help-text")
        yield Footer()

    def on_mount(self) -> None:
        self.title = self.vulnerability_id

    def action_evidence(self) -> None:
        self.query_one("#evidence-table", DataTable).scroll_visible()
        self.query_one("#evidence-table", DataTable).focus()


class ObservatoryApp(App):
    CSS_PATH = "app.tcss"
    TITLE = "OpenSource Security Observatory"
    BINDINGS = [
        Binding("/", "search", "Поиск"),
        Binding("f", "filter", "Фильтр"),
        Binding("s", "snapshot", "Snapshot"),
        Binding("x", "export", "CSV"),
        Binding("v", "validation", "Validation"),
        Binding("q", "back_or_quit", "Назад/выход"),
    ]

    def __init__(
        self,
        repository: ReportRepository,
        export_dir: Path,
        run_id: str = "latest",
    ) -> None:
        super().__init__()
        self.repository = repository
        self.export_dir = export_dir
        self.requested_run_id = run_id
        self.snapshot: SnapshotSummary | None = None
        self._vulnerability_keys: dict[str, tuple[str, str]] = {}

    def compose(self) -> ComposeResult:
        yield Header()
        with Horizontal(id="snapshot-toolbar"):
            yield Static("Загрузка snapshot…", id="snapshot-label")
            yield Button("Сменить snapshot", id="snapshot-button")
        with TabbedContent(id="main-tabs", initial="overview"):
            with TabPane("Обзор", id="overview"):
                yield Static("Загрузка…", id="overview-summary", classes="panel")
                yield DataTable(id="overview-projects")
            with TabPane("Проекты", id="projects"):
                with Horizontal(id="project-filters"):
                    yield Input(placeholder="Поиск проекта", id="project-search")
                    yield Select(
                        _CLASSIFICATIONS,
                        id="project-classification",
                        value="",
                        allow_blank=False,
                    )
                    yield Button("Применить", id="apply-filter")
                yield Static("", id="projects-summary")
                yield DataTable(id="project-table")
            with TabPane("Уязвимости", id="vulnerabilities"):
                yield DataTable(id="vulnerability-table")
            with TabPane("Validation", id="validation"):
                yield Static("Загрузка…", id="validation-summary", classes="panel")
                yield DataTable(id="validation-table")
            with TabPane("Snapshot", id="snapshot"):
                with VerticalScroll(id="snapshot-scroll"):
                    yield Static("Загрузка…", id="snapshot-details", classes="panel")
                    yield DataTable(id="artifact-table")
        yield Footer()

    def on_mount(self) -> None:
        self._prepare_table(
            "overview-projects",
            ["Проект", "HHI", "Top-1", "Уязвимости", "Coverage"],
        )
        self._prepare_table(
            "project-table",
            ["Проект", "HHI", "Top-1", "Уязвимости", "Coverage"],
        )
        self._prepare_table(
            "vulnerability-table",
            ["Проект", "Уязвимость", "Класс", "Fixed", "Статус"],
        )
        self._prepare_table("validation-table", ["Уровень", "Код", "Сущность", "Детали"])
        self._prepare_table("artifact-table", ["Файл", "Строки", "SHA-256"])
        try:
            self.load_snapshot(self.requested_run_id)
        except (ReportLookupError, SnapshotError) as exc:
            self._show_repository_error(str(exc))

    def load_snapshot(self, run_id: str) -> None:
        snapshot = self.repository.get_snapshot(run_id)
        self.snapshot = snapshot
        self.sub_title = snapshot.run_id
        self.query_one("#snapshot-label", Static).update(
            Text(f"Snapshot: {snapshot.run_id} · {snapshot.created_at.isoformat()}")
        )
        overview = self.repository.get_overview(snapshot.run_id)
        self.query_one("#overview-summary", Static).update(
            Text(
                f"Проекты: {overview.projects} · Уязвимости: {overview.vulnerabilities}\n"
                f"Исправления при публикации: {overview.coverage.patch_available_at_publication} · "
                f"Censored: {overview.coverage.right_censored}\n"
                f"Maintenance windows: {overview.coverage.with_maintenance_window} · "
                f"Неподтверждённые mappings: {overview.unvalidated_repositories}\n"
                "HHI — концентрация commit activity, не release authority."
            )
        )
        projects = self._all_projects()
        self._populate_project_tables(projects)
        self._populate_vulnerabilities(projects)
        self._populate_validation()
        self._populate_snapshot_details()
        self._apply_project_filters()

    def _show_repository_error(self, message: str) -> None:
        text = Text(f"Ошибка загрузки: {message}\nПроверьте адрес API и повторите запрос.")
        self.query_one("#snapshot-label", Static).update(text)
        self.query_one("#overview-summary", Static).update(text)
        self.notify(message, title="Observatory", severity="error")

    def _all_projects(self) -> list[Any]:
        if not self.snapshot:
            return []
        items = []
        offset = 0
        while True:
            page = self.repository.list_projects(
                self.snapshot.run_id,
                offset=offset,
                limit=100,
            )
            items.extend(page.items)
            offset += len(page.items)
            if offset >= page.total or not page.items:
                return items

    def _populate_project_tables(self, projects: list[Any]) -> None:
        for table_id in ("overview-projects", "project-table"):
            table = self.query_one(f"#{table_id}", DataTable)
            table.clear()
            for project in projects:
                table.add_row(
                    project.project_id,
                    _value(project.latest_hhi),
                    _percent(project.latest_top_1_share),
                    str(project.coverage.vulnerabilities),
                    f"{project.coverage.with_maintenance_window}/{project.coverage.vulnerabilities}",
                    key=project.project_id,
                )

    def _populate_vulnerabilities(self, projects: list[Any]) -> None:
        table = self.query_one("#vulnerability-table", DataTable)
        table.clear()
        self._vulnerability_keys.clear()
        if not self.snapshot:
            return
        for project in projects:
            offset = 0
            while True:
                page = self.repository.list_vulnerabilities(
                    self.snapshot.run_id,
                    project.project_id,
                    offset=offset,
                    limit=100,
                )
                for vulnerability in page.items:
                    key = json.dumps(
                        [project.project_id, vulnerability.vulnerability_id],
                        ensure_ascii=False,
                    )
                    self._vulnerability_keys[key] = (
                        project.project_id,
                        vulnerability.vulnerability_id,
                    )
                    fix = vulnerability.fix_observation
                    table.add_row(
                        project.project_id,
                        vulnerability.vulnerability_id,
                        vulnerability.fix_observation.classification,
                        fix.fixed_version or "Нет данных",
                        fix.display_status,
                        key=key,
                    )
                offset += len(page.items)
                if offset >= page.total or not page.items:
                    break

    def _populate_validation(self) -> None:
        if not self.snapshot:
            return
        validation = self.repository.get_validation(self.snapshot.run_id)
        self.query_one("#validation-summary", Static).update(
            Text(
                f"Статус: {validation.status}\n"
                f"Ошибки: {validation.error_count} · Предупреждения: {validation.warning_count}"
            )
        )
        table = self.query_one("#validation-table", DataTable)
        table.clear()
        for level, notices in (("ERROR", validation.errors), ("WARNING", validation.warnings)):
            for notice in notices:
                table.add_row(level, notice.code, notice.entity, notice.detail)

    def _populate_snapshot_details(self) -> None:
        if not self.snapshot:
            return
        manifest = self.repository.get_manifest(self.snapshot.run_id)
        exclusions = self.repository.list_exclusions(self.snapshot.run_id, limit=100)
        self.query_one("#snapshot-details", Static).update(
            Text(
                f"Run ID: {manifest.collection_run_id}\n"
                f"Config SHA-256: {manifest.research_config_sha256}\n"
                f"Raw manifest SHA-256: {manifest.raw_snapshot_manifest_sha256}\n"
                f"Raw objects: {manifest.raw_object_count} · "
                f"Observations: {manifest.observation_count}\n"
                f"Schema: {manifest.database_schema_version} · "
                f"Analysis: {manifest.analysis_version}\n"
                f"Exclusions shown: {len(exclusions.items)} / {exclusions.total}\n"
                "x — экспорт observations CSV"
            )
        )
        table = self.query_one("#artifact-table", DataTable)
        table.clear()
        for name, artifact in sorted(manifest.files.items()):
            table.add_row(name, str(artifact.rows), artifact.sha256)

    def _apply_project_filters(self) -> None:
        if not self.snapshot:
            return
        search = self.query_one("#project-search", Input).value.strip() or None
        classification = self.query_one("#project-classification", Select).value
        try:
            page = self.repository.list_projects(
                self.snapshot.run_id,
                limit=100,
                search=search,
                classification=str(classification) if classification else None,
            )
        except (ReportLookupError, SnapshotError) as exc:
            self.query_one("#projects-summary", Static).update(Text(f"Ошибка: {exc}"))
            self.notify(str(exc), severity="error")
            return
        table = self.query_one("#project-table", DataTable)
        table.clear()
        for project in page.items:
            table.add_row(
                project.project_id,
                _value(project.latest_hhi),
                _percent(project.latest_top_1_share),
                str(project.coverage.vulnerabilities),
                f"{project.coverage.with_maintenance_window}/{project.coverage.vulnerabilities}",
                key=project.project_id,
            )
        self.query_one("#projects-summary", Static).update(Text(f"Найдено проектов: {page.total}"))

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "snapshot-button":
            self.action_snapshot()
        elif event.button.id == "apply-filter":
            self._apply_project_filters()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "project-search":
            self._apply_project_filters()

    def on_select_changed(self, event: Select.Changed) -> None:
        if event.select.id == "project-classification":
            self._apply_project_filters()

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        if not self.snapshot:
            return
        table_id = event.data_table.id
        key = str(event.row_key.value)
        try:
            if table_id in {"overview-projects", "project-table"}:
                self.push_screen(ProjectScreen(self.repository, self.snapshot, key))
            elif table_id == "vulnerability-table":
                project_id, vulnerability_id = self._vulnerability_keys[key]
                self.push_screen(
                    VulnerabilityScreen(
                        self.repository,
                        self.snapshot,
                        project_id,
                        vulnerability_id,
                    )
                )
        except (ReportLookupError, SnapshotError) as exc:
            self.notify(str(exc), title="Не удалось открыть запись", severity="error")

    def action_search(self) -> None:
        self.query_one("#main-tabs", TabbedContent).active = "projects"
        self.query_one("#project-search", Input).focus()

    def action_filter(self) -> None:
        self.query_one("#main-tabs", TabbedContent).active = "projects"
        self.query_one("#project-classification", Select).focus()

    def action_snapshot(self) -> None:
        try:
            snapshots = self.repository.list_snapshots()
            if not snapshots:
                return
            current = self.snapshot.run_id if self.snapshot else "latest"
            ids = [snapshot.run_id for snapshot in snapshots]
            next_index = (ids.index(current) + 1) % len(ids) if current in ids else 0
            self.load_snapshot(snapshots[next_index].run_id)
            self.notify(f"Snapshot: {snapshots[next_index].run_id}")
        except (ReportLookupError, SnapshotError) as exc:
            self._show_repository_error(str(exc))

    def action_export(self) -> None:
        if not self.snapshot:
            return
        try:
            content = self.repository.export_observations_csv(self.snapshot.run_id)
        except (ReportLookupError, SnapshotError) as exc:
            self.notify(str(exc), title="Экспорт не выполнен", severity="error")
            return
        self.export_dir.mkdir(parents=True, exist_ok=True)
        path = self.export_dir / "tui-observations.csv"
        path.write_text(content, encoding="utf-8")
        self.notify(f"CSV сохранён: {path}")

    def action_validation(self) -> None:
        while len(self.screen_stack) > 1:
            self.pop_screen()
        self.query_one("#main-tabs", TabbedContent).active = "validation"

    def action_back_or_quit(self) -> None:
        if len(self.screen_stack) > 1:
            self.pop_screen()
        else:
            self.exit()

    def _prepare_table(self, table_id: str, columns: list[str]) -> None:
        table = self.query_one(f"#{table_id}", DataTable)
        table.cursor_type = "row"
        table.add_columns(*columns)


def _timeline_events(vulnerability: VulnerabilityDetails) -> list[dict[str, Any]]:
    publication = vulnerability.publication
    events = [
        {
            "label": "Исправленный релиз",
            "version": vulnerability.fix_observation.fixed_version,
            "at": vulnerability.fix_observation.fixed_release_at,
        },
        {"label": "NVD", "version": None, "at": publication.nvd_published_at},
        {"label": "GHSA", "version": None, "at": publication.ghsa_published_at},
    ]
    return sorted(
        (event for event in events if event["at"] is not None),
        key=lambda event: event["at"],
    )


def _value(value: Any) -> str:
    return "Нет данных" if value is None else str(value)


def _percent(value: float | None) -> str:
    return "Нет данных" if value is None else f"{value * 100:.1f}%"


def _date(value: datetime | None) -> str:
    if value is None:
        return "Нет данных"
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).strftime("%d.%m.%Y %H:%M:%S UTC")
