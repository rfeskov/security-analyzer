from __future__ import annotations

import webbrowser
from datetime import UTC, datetime
from pathlib import Path

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import (
    Button,
    DataTable,
    Footer,
    Header,
    Input,
    Select,
    Static,
    TextArea,
)

from observatory.review.rules import (
    validate_cross_review_rows,
    validate_upstream_review_row,
)
from observatory.review.workbooks import (
    WorkbookSpec,
    best_evidence_url,
    evidence_candidates,
    is_pending,
    read_workbook,
    row_title,
    workbook_path,
    write_workbook_atomic,
)

LABELS = ("correct", "incorrect", "uncertain", "not_applicable")
LABEL_OPTIONS = (
    ("Pending", "pending"),
    ("Correct", "correct"),
    ("Incorrect", "incorrect"),
    ("Uncertain", "uncertain"),
    ("Not applicable", "not_applicable"),
)
FILTER_OPTIONS = (
    ("Needs human review", "pending"),
    ("All rows", "all"),
    ("Correct", "correct"),
    ("Incorrect", "incorrect"),
    ("Uncertain", "uncertain"),
    ("Not applicable", "not_applicable"),
)


class ReviewApp(App[None]):
    CSS_PATH = Path(__file__).with_name("app.tcss")
    BINDINGS = [
        Binding("ctrl+s", "save", "Save"),
        Binding("n", "next_pending", "Next pending"),
        Binding("o", "open_evidence", "Open evidence"),
        Binding("q", "quit", "Quit"),
    ]

    def __init__(self, spec: WorkbookSpec, path: Path, reviewer_id: str) -> None:
        super().__init__()
        self.spec = spec
        self.path = path
        self.default_reviewer_id = reviewer_id
        self.fields, self.rows = read_workbook(path)
        self.saved_rows = {row["review_id"]: row.copy() for row in self.rows}
        self.current_id: str | None = None
        self.dirty_ids: set[str] = set()
        self._suspend_events = False
        self._quit_confirmed = False

    def compose(self) -> ComposeResult:
        yield Header()
        with Horizontal(id="toolbar"):
            yield Input(value=self.default_reviewer_id, id="reviewer-id", placeholder="Reviewer ID")
            yield Select(FILTER_OPTIONS, value="pending", id="filter", allow_blank=False)
            yield Input(id="search", placeholder="Filter project, advisory or vulnerability")
        with Horizontal(id="main"):
            with Vertical(id="navigator"):
                yield Static(id="progress")
                yield DataTable(id="rows", cursor_type="row")
            with VerticalScroll(id="editor"):
                yield Static(id="details", classes="panel")
                yield Static("Evidence links · best first", classes="section-title")
                yield Static(id="evidence", classes="panel")
                yield Static(id="review-checklist", classes="panel")
                yield Static("Your review", classes="section-title")
                yield Select(LABEL_OPTIONS, value="pending", id="label", allow_blank=False)
                yield Input(id="error-type", placeholder="error_type (optional)")
                yield Input(id="evidence-url", placeholder="evidence_url (required)")
                for field in self.spec.extra_edit_fields:
                    yield Input(id=f"extra-{field}", placeholder=field)
                yield TextArea(id="notes", placeholder="notes (required)")
                with Horizontal(id="actions"):
                    yield Button("Save", id="save", variant="primary")
                    yield Button("Next pending", id="next")
                    yield Button("Open evidence", id="open")
        yield Static(id="message")
        yield Footer()

    def on_mount(self) -> None:
        self.title = self.spec.title
        table = self.query_one("#rows", DataTable)
        table.add_columns("Status", "Item")
        self._refresh_rows()
        table.focus()

    @property
    def current_row(self) -> dict[str, str] | None:
        if self.current_id is None:
            return None
        return next(row for row in self.rows if row["review_id"] == self.current_id)

    def _refresh_rows(self) -> None:
        self._store_draft()
        self._suspend_events = True
        try:
            table = self.query_one("#rows", DataTable)
            table.clear()
            filter_value = str(self.query_one("#filter", Select).value)
            search = self.query_one("#search", Input).value.casefold().strip()
            visible = []
            for row in self.rows:
                if filter_value == "pending" and not is_pending(row):
                    continue
                if filter_value not in {"pending", "all"} and row.get("label", "") != filter_value:
                    continue
                if search and search not in row_title(row).casefold():
                    continue
                visible.append(row)
            for row in visible:
                table.add_row(
                    row.get("label", "") or "pending",
                    row_title(row),
                    key=row["review_id"],
                )
            self.query_one("#progress", Static).update(self._progress_text(len(visible)))
            if not visible:
                self.current_id = None
                self.query_one("#details", Static).update("No rows match the current filter.")
                self.query_one("#evidence", Static).update("")
                return
            visible_ids = {row["review_id"] for row in visible}
            if self.current_id not in visible_ids:
                self.current_id = next(
                    (row["review_id"] for row in visible if is_pending(row)),
                    visible[0]["review_id"],
                )
            self._load_current()
            table.move_cursor(
                row=next(
                    index
                    for index, row in enumerate(visible)
                    if row["review_id"] == self.current_id
                )
            )
        finally:
            self._suspend_events = False

    def _progress_text(self, visible: int) -> str:
        decided = sum(
            row.get("label") in {"correct", "incorrect", "not_applicable"} for row in self.rows
        )
        pending = sum(is_pending(row) for row in self.rows)
        human = sum(row.get("reviewer_type") == "human" for row in self.rows)
        return (
            f"{len(self.rows)} rows · {visible} visible · {decided} decided · "
            f"{pending} pending · {human} human"
        )

    def _load_current(self) -> None:
        row = self.current_row
        if row is None:
            return
        details = [f"[bold]{row_title(row)}[/bold]"]
        details.extend(
            f"[bold]{field}[/bold]: {row.get(field, '') or '—'}"
            for field in self.spec.detail_fields
        )
        self.query_one("#details", Static).update("\n".join(details))
        urls = evidence_candidates(row, self.spec)
        evidence = [f"{index}. {url}" for index, url in enumerate(urls, start=1)]
        self.query_one("#evidence", Static).update("\n".join(evidence) or "No source links")
        self.query_one("#review-checklist", Static).update(self.spec.review_prompt)
        self.query_one("#label", Select).value = row.get("label") or "pending"
        self.query_one("#error-type", Input).value = row.get("error_type", "")
        self.query_one("#evidence-url", Input).value = row.get("evidence_url", "")
        for field in self.spec.extra_edit_fields:
            self.query_one(f"#extra-{field}", Input).value = row.get(field, "")
        self.query_one("#notes", TextArea).text = row.get("notes", "")

    def _store_draft(self) -> None:
        row = self.current_row
        if row is None or self._suspend_events:
            return
        row["label"] = str(self.query_one("#label", Select).value)
        if row["label"] == "pending":
            row["label"] = ""
        row["error_type"] = self.query_one("#error-type", Input).value.strip()
        row["evidence_url"] = self.query_one("#evidence-url", Input).value.strip()
        row["notes"] = self.query_one("#notes", TextArea).text.strip()
        row["reviewer_id"] = self.query_one("#reviewer-id", Input).value.strip()
        for field in self.spec.extra_edit_fields:
            row[field] = self.query_one(f"#extra-{field}", Input).value.strip()
        if row != self.saved_rows[row["review_id"]]:
            self.dirty_ids.add(row["review_id"])
        else:
            self.dirty_ids.discard(row["review_id"])

    def action_save(self) -> None:
        row = self.current_row
        if row is None:
            self.notify("No row selected", severity="warning")
            return
        self._store_draft()
        label = row.get("label", "")
        if label not in LABELS:
            self.notify("Choose correct, incorrect, uncertain or not_applicable", severity="error")
            return
        for field in ("reviewer_id", "evidence_url", "notes"):
            if not row.get(field, "").strip():
                self.notify(f"Required field is empty: {field}", severity="error")
                return
        if (
            self.spec.filename == "fix-omission-review.csv"
            and not row.get("upstream_search_scope", "").strip()
        ):
            self.notify("upstream_search_scope is required", severity="error")
            return
        row["reviewer_type"] = "human"
        row["validated_at"] = datetime.now(UTC).isoformat()
        try:
            if self.spec.filename == "cross-ecosystem-review.csv":
                validate_cross_review_rows([row])
            elif self.spec.filename == "fix-omission-review.csv":
                validate_upstream_review_row(row)
            write_workbook_atomic(self.path, self.fields, self.rows)
        except (OSError, ValueError) as exc:
            self.notify(str(exc), title="Review was not saved", severity="error")
            return
        self.saved_rows[row["review_id"]] = row.copy()
        self.dirty_ids.discard(row["review_id"])
        self._quit_confirmed = False
        self.notify(f"Saved {row['review_id']}", title="Review saved")
        self._refresh_rows()

    def action_next_pending(self) -> None:
        if not self.rows:
            return
        start = next(
            (index for index, row in enumerate(self.rows) if row["review_id"] == self.current_id),
            0,
        )
        pending = next(
            (
                row
                for offset in range(1, len(self.rows) + 1)
                if is_pending(row := self.rows[(start + offset) % len(self.rows)])
            ),
            None,
        )
        if pending is None:
            self.notify("No rows pending human review remain", title="All rows reviewed")
            return
        self.current_id = pending["review_id"]
        self.query_one("#filter", Select).value = "pending"
        self._refresh_rows()

    def action_open_evidence(self) -> None:
        row = self.current_row
        if row is None:
            return
        url = best_evidence_url(row, self.spec)
        if url is None:
            self.notify("No HTTP evidence URL on this row", severity="warning")
            return
        webbrowser.open(url)
        self.notify(f"Opened {url}")

    async def action_quit(self) -> None:
        self._store_draft()
        if self.dirty_ids and not self._quit_confirmed:
            self._quit_confirmed = True
            self.notify(
                f"Unsaved changes in {len(self.dirty_ids)} row(s); press q again to discard",
                severity="warning",
            )
            return
        self.exit()

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        if self._suspend_events:
            return
        review_id = str(event.row_key.value)
        if not review_id or review_id == self.current_id:
            return
        self._store_draft()
        self.current_id = review_id
        self._load_current()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        actions = {
            "save": self.action_save,
            "next": self.action_next_pending,
            "open": self.action_open_evidence,
        }
        if event.button.id is not None:
            actions[event.button.id]()

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id == "search":
            self._refresh_rows()

    def on_select_changed(self, event: Select.Changed) -> None:
        if event.select.id == "filter":
            self._refresh_rows()
        elif event.select.id == "label":
            self._store_draft()


def run_review(workbook: str, directory: Path, reviewer_id: str) -> None:
    spec, path = workbook_path(workbook, directory)
    ReviewApp(spec, path, reviewer_id).run()
