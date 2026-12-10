from __future__ import annotations

import argparse
import html
import json
from pathlib import Path
from typing import Any


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def dump(value: Any) -> str:
    return html.escape(json.dumps(value, indent=2, ensure_ascii=False))


def panel(kicker: str, title: str, body: str, wide: bool = False) -> str:
    class_name = "panel wide" if wide else "panel"
    return (
        f'<section class="{class_name}"><div class="kicker">{html.escape(kicker)}</div>'
        f"<h2>{html.escape(title)}</h2><pre>{body}</pre></section>"
    )


def records_table(records: list[dict[str, Any]], start: int = 1) -> str:
    rows = []
    for index, record in enumerate(records, start=start):
        rows.append(
            "<tr>"
            f"<td>{index}</td><td>{html.escape(record['name'])}</td>"
            f"<td class='id'>{html.escape(record['id'])}</td>"
            f"<td>{html.escape(record['created_at'])}</td></tr>"
        )
    return (
        "<table><thead><tr><th>#</th><th>Name</th><th>Record ID</th>"
        "<th>Created at</th></tr></thead><tbody>" + "".join(rows) + "</tbody></table>"
    )


def page(filename: str, title: str, subtitle: str, content: str, run_at: str, output: Path) -> None:
    document = f"""<!doctype html>
<html><head><meta charset="utf-8">
<title>{html.escape(title)}</title><style>
* {{ box-sizing:border-box; }}
body {{
 margin:0; background:#eef2f7; color:#172033;
 font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;
}}
header {{ background:#142b4a; color:white; padding:24px 34px 20px; }}
h1 {{ font-size:28px; margin:0 0 7px; }}
header p {{ margin:0; color:#c8d8ee; font-size:16px; }}
main {{ padding:22px; display:grid; grid-template-columns:1fr 1fr; gap:18px; }}
.panel {{
 background:white; border:1px solid #d4dce8; border-radius:12px;
 padding:19px; overflow:hidden; box-shadow:0 3px 12px #18315412;
}}
.wide {{ grid-column:1/-1; }}
.kicker {{
 color:#52627a; text-transform:uppercase; font-size:13px;
 font-weight:700; letter-spacing:.08em;
}}
h2 {{ font-size:20px; margin:7px 0 13px; }}
pre {{
 white-space:pre-wrap; overflow-wrap:anywhere;
 font:14px/1.45 ui-monospace,SFMono-Regular,Menlo,monospace; margin:0;
}}
table {{
 width:100%; border-collapse:collapse; background:white;
 border-radius:10px; overflow:hidden; font-size:13px;
}}
th {{ background:#dfe8f3; text-align:left; }}
th,td {{ padding:8px; border-bottom:1px solid #e7ecf2; vertical-align:top; }}
td.id {{
 font:11px ui-monospace,SFMono-Regular,Menlo,monospace; overflow-wrap:anywhere;
}}
.metric {{
 display:inline-block; padding:8px 12px; border-radius:8px; margin:4px;
 background:#e0f3e8; color:#136b38; font-weight:700;
}}
.bad {{ background:#fde6e4; color:#a12c24; }}
footer {{ padding:0 30px 18px; color:#5b6a7e; font-size:13px; }}
</style></head><body>
<header><h1>{html.escape(title)}</h1><p>{html.escape(subtitle)}</p></header>
<main>{content}</main>
<footer>Actual Docker/API evidence · Run {html.escape(run_at)}<br>
Authorization headers not shown</footer></body></html>"""
    (output / filename).write_text(document, encoding="utf-8")


def render_panels(output: Path) -> None:
    manifest = read_json(output / "backup/backup-manifest.json")
    before_backup = read_json(output / "records-before-backup.json")
    before_failure = read_json(output / "records-before-failure.json")
    after_failure = read_json(output / "records-after-failure.json")
    after_restore = read_json(output / "records-after-restore.json")
    after_write = read_json(output / "records-after-write.json")
    results = read_json(output / "recovery-results.json")
    run_at = results["snapshot_at"]
    html_dir = output / "html"
    html_dir.mkdir(parents=True, exist_ok=True)

    page(
        "S1.html",
        "PW7 · Five records and consistent backup",
        "Snapshot created after the first five API writes",
        panel(
            "Backup manifest",
            "SQLite online backup stored outside the working volume",
            dump(
                {
                    "snapshot_at": manifest["snapshot_at"],
                    "completed_at": manifest["completed_at"],
                    "sha256": manifest["backup_sha256"],
                    "integrity_check": manifest["integrity_check"],
                }
            ),
            True,
        )
        + panel(
            "API records", "Five original projects", records_table(before_backup["records"]), True
        ),
        run_at,
        html_dir,
    )
    page(
        "S2.html",
        "PW7 · Seven records before failure",
        "Two additional records were created after the backup",
        panel(
            "Pre-backup set",
            "Records 1–5 included in the snapshot",
            records_table(before_failure["records"][:5]),
            True,
        )
        + panel(
            "Post-backup set",
            "Records 6–7 not included in the snapshot",
            records_table(before_failure["records"][5:], start=6),
            True,
        ),
        run_at,
        html_dir,
    )
    page(
        "S3.html",
        "PW8 · Working data store lost",
        "A new empty Docker volume replaced the removed working volume",
        panel(
            "Empty application",
            "GET /api/v1/projects → 200 with zero records",
            dump(
                {
                    "project_count": after_failure["count"],
                    "records": after_failure["records"],
                    "working_volume_removed": after_failure["working_volume_removed"],
                }
            ),
        )
        + panel(
            "Previous records unavailable",
            "All seven previous IDs return 404",
            dump(
                {
                    "checked_ids": len(after_failure["unavailable_previous_records"]),
                    "statuses": sorted(
                        {item["status"] for item in after_failure["unavailable_previous_records"]}
                    ),
                    "failure_verified_at": results["failure_unavailable_verified_at"],
                }
            ),
        ),
        run_at,
        html_dir,
    )
    page(
        "S4.html",
        "PW8 · Five original records restored",
        "Restore into a clean data store preserved the pre-backup JSON exactly",
        panel(
            "Verification",
            "Content and loss checks",
            dump(
                {
                    "restored_count": after_restore["count"],
                    "content_matches_pre_backup": after_restore["content_matches_pre_backup"],
                    "post_backup_ids_absent": len(after_restore["absent_post_backup_records"]),
                    "absent_status": 404,
                    "actual_lost_records": results["actual_lost_records"],
                }
            ),
            True,
        )
        + panel(
            "Restored records",
            "Original project IDs and timestamps",
            records_table(after_restore["records"]),
            True,
        ),
        run_at,
        html_dir,
    )
    page(
        "S5.html",
        "PW8 · Recovery verified by reading and writing",
        "A new record was accepted and retrieved after restoration",
        panel(
            "New write",
            "201 Created followed by 200 OK",
            dump(
                {
                    "created_record": after_write["created_record"],
                    "read_back_verified": after_write["write_and_read_verified"],
                    "record_count_after_write": after_write["count"],
                }
            ),
        )
        + panel(
            "Objectives",
            "Measured results against predeclared targets",
            f'<span class="metric">Recovery: {results["recovery_time_seconds"]}s</span>'
            f'<span class="metric">RTO: {results["rto_target_seconds"]}s · '
            f"met={results['rto_met']}</span>"
            f'<span class="metric">Loss window: '
            f"{results['data_loss_window_seconds']}s</span>"
            f'<span class="metric">RPO: {results["rpo_target_seconds"]}s · '
            f"met={results['rpo_met']}</span>"
            f'<span class="metric bad">Actually lost: '
            f"{results['actual_lost_records']} records</span>",
        ),
        run_at,
        html_dir,
    )


def capture_panels(output: Path) -> None:
    from playwright.sync_api import sync_playwright

    screenshot_dir = output / "screenshots"
    screenshot_dir.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        browser_page = browser.new_page(viewport={"width": 1440, "height": 1000})
        for index in range(1, 6):
            source = output / "html" / f"S{index}.html"
            browser_page.goto(source.as_uri(), wait_until="load")
            browser_page.screenshot(
                path=str(screenshot_dir / f"S{index}.png"),
                full_page=True,
            )
        browser.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Render PW7–8 evidence as screenshot-ready HTML")
    parser.add_argument("--output", type=Path, default=Path("artifacts/saas78"))
    parser.add_argument("--screenshots", action="store_true", help="Capture PNGs with Playwright")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    output = (root / args.output).resolve()
    render_panels(output)
    print(f"Evidence panels: {output / 'html'}")
    if args.screenshots:
        capture_panels(output)
        print(f"Screenshots: {output / 'screenshots'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
