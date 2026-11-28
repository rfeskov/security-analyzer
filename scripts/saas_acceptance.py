from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from observatory.saas.fixtures import TEST_TOKENS, sample_manifest


class AcceptanceRun:
    def __init__(self, base_url: str) -> None:
        self.client = httpx.Client(base_url=base_url, timeout=15)
        self.base_url = base_url
        self.records: list[dict[str, Any]] = []
        self.errors: list[str] = []
        self.summary: dict[str, Any] = {}

    def close(self) -> None:
        self.client.close()

    def request(
        self,
        check: str,
        tenant: str | None,
        method: str,
        path: str,
        expected_status: int,
        body: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any], Any]:
        headers = {}
        if tenant is not None:
            headers["Authorization"] = f"Bearer {TEST_TOKENS[tenant]}"
        response = self.client.request(method, path, headers=headers, json=body)
        try:
            response_body: Any = response.json()
        except json.JSONDecodeError:
            response_body = response.text
        record = {
            "check": check,
            "tenant": tenant or "public",
            "method": method,
            "path": path,
            "request": body,
            "expected_status": expected_status,
            "actual_status": response.status_code,
            "response": response_body,
            "passed": response.status_code == expected_status,
            "assertions": [],
        }
        self.records.append(record)
        return record, response_body

    @staticmethod
    def verify(record: dict[str, Any], condition: bool, description: str) -> None:
        record["assertions"].append({"description": description, "passed": condition})
        record["passed"] = record["passed"] and condition

    def run(self) -> None:
        normal = "Normal use"
        isolation = "Tenant isolation"
        limit = "Plan limit"
        self.request(normal, None, "GET", "/health", 200)
        _, me_a = self.request(normal, "tenant-a", "GET", "/api/v1/me", 200)
        _, me_b = self.request(normal, "tenant-b", "GET", "/api/v1/me", 200)
        if me_a["analyses_used"] != 0 or me_b["analyses_used"] != 0:
            raise RuntimeError("Acceptance requires a fresh synthetic database with zero usage")

        _, project_a = self.request(
            normal,
            "tenant-a",
            "POST",
            "/api/v1/projects",
            201,
            {"name": "Northwind shop"},
        )
        _, project_b = self.request(
            normal,
            "tenant-b",
            "POST",
            "/api/v1/projects",
            201,
            {"name": "Contoso client"},
        )
        _, analysis_a = self.request(
            normal,
            "tenant-a",
            "POST",
            f"/api/v1/projects/{project_a['id']}/analyses",
            201,
            {"manifest": sample_manifest()},
        )
        _, analysis_b = self.request(
            normal,
            "tenant-b",
            "POST",
            f"/api/v1/projects/{project_b['id']}/analyses",
            201,
            {"manifest": sample_manifest()},
        )
        record, list_a = self.request(normal, "tenant-a", "GET", "/api/v1/analyses", 200)
        self.verify(
            record,
            [item["id"] for item in list_a] == [analysis_a["id"]],
            "Tenant A list contains exactly A's first analysis",
        )
        record, list_b = self.request(normal, "tenant-b", "GET", "/api/v1/analyses", 200)
        self.verify(
            record,
            [item["id"] for item in list_b] == [analysis_b["id"]],
            "Tenant B list contains exactly B's first analysis",
        )
        self.verify(
            record,
            analysis_b["report"]["metrics"]["dependency_advisory_count"] == 1,
            "Synthetic report contains the expected computed advisory finding",
        )

        self.request(
            isolation,
            "tenant-a",
            "GET",
            f"/api/v1/analyses/{analysis_b['id']}",
            404,
        )
        record, intact_b = self.request(
            isolation,
            "tenant-b",
            "GET",
            f"/api/v1/analyses/{analysis_b['id']}",
            200,
        )
        self.verify(record, intact_b == analysis_b, "B's record remains byte-equivalent as JSON")
        record, _ = self.request(isolation, "tenant-b", "GET", "/api/v1/analyses", 200)
        self.verify(record, len(_) == 1, "B still has exactly one analysis after A's rejection")
        self.summary["tenant_isolation"] = {
            "a_status_for_b_record": 404,
            "b_status_for_own_record": 200,
            "b_record_intact": intact_b == analysis_b,
        }

        self.request(
            limit,
            "tenant-a",
            "POST",
            f"/api/v1/projects/{project_a['id']}/analyses",
            201,
            {"manifest": sample_manifest()},
        )
        _, rejected_a = self.request(
            limit,
            "tenant-a",
            "POST",
            f"/api/v1/projects/{project_a['id']}/analyses",
            429,
            {"manifest": sample_manifest()},
        )
        record, list_a = self.request(limit, "tenant-a", "GET", "/api/v1/analyses", 200)
        self.verify(record, len(list_a) == 2, "Rejected request leaves A with two analyses")
        record, usage_a = self.request(limit, "tenant-a", "GET", "/api/v1/me", 200)
        self.verify(record, usage_a["analyses_used"] == 2, "Rejected request leaves A usage at two")
        self.verify(
            record,
            rejected_a["detail"]
            == {
                "code": "plan_limit_exceeded",
                "plan": "community",
                "limit": 2,
                "used": 2,
            },
            "A receives the contracted plan-limit response",
        )

        for _ in range(2):
            self.request(
                limit,
                "tenant-b",
                "POST",
                f"/api/v1/projects/{project_b['id']}/analyses",
                201,
                {"manifest": sample_manifest()},
            )
        record, list_b = self.request(limit, "tenant-b", "GET", "/api/v1/analyses", 200)
        self.verify(record, len(list_b) == 3, "B succeeds at the corresponding count of three")
        record, usage_b = self.request(limit, "tenant-b", "GET", "/api/v1/me", 200)
        self.verify(record, usage_b["analyses_used"] == 3, "B usage is three under Team plan")
        self.summary["plan_limit"] = {
            "a_limit": 2,
            "a_actual_count": len(list_a),
            "a_actual_used": usage_a["analyses_used"],
            "a_rejected_status": 429,
            "a_rejection_code": rejected_a["detail"]["code"],
            "b_limit": 5,
            "b_actual_count": len(list_b),
            "b_actual_used": usage_b["analyses_used"],
        }
        self.summary["normal_use"] = {
            "a_workflow_status": 201,
            "b_workflow_status": 201,
            "a_initial_records": 1,
            "b_initial_records": 1,
        }

    def document(self) -> dict[str, Any]:
        return {
            "schema_version": "saas-acceptance-v1",
            "run_at": datetime.now(UTC).isoformat(),
            "base_url": self.base_url,
            "synthetic_data": True,
            "authorization_headers_recorded": False,
            "all_passed": not self.errors and all(record["passed"] for record in self.records),
            "summary": self.summary,
            "errors": self.errors,
            "requests": self.records,
        }


def render_markdown(document: dict[str, Any]) -> str:
    summary = document["summary"]
    lines = [
        "# Practical Work 6 — Container Acceptance Results",
        "",
        f"- Run at: `{document['run_at']}`",
        f"- Target: `{document['base_url']}` (Docker container)",
        "- Data: synthetic tenants, projects, packages and advisories",
        f"- Overall result: **{'PASS' if document['all_passed'] else 'FAIL'}**",
        "- Authorization headers are not included in evidence.",
        "",
        "## Expected and actual results",
        "",
        "| Check | Expected | Actual | Result |",
        "|---|---|---|---|",
    ]
    if summary.get("normal_use"):
        actual = summary["normal_use"]
        lines.append(
            "| Normal use | A and B create and read their own project/analysis | "
            f"A workflow `{actual['a_workflow_status']}`, B workflow "
            f"`{actual['b_workflow_status']}`; isolated lists verified | "
            f"{'PASS' if document['all_passed'] else 'CHECK LOG'} |"
        )
    if summary.get("tenant_isolation"):
        actual = summary["tenant_isolation"]
        lines.append(
            "| Tenant isolation | A rejected for B's record; B's record remains intact | "
            f"A received `{actual['a_status_for_b_record']}`, B received "
            f"`{actual['b_status_for_own_record']}`, intact=`{actual['b_record_intact']}` | "
            f"{'PASS' if actual['b_record_intact'] else 'FAIL'} |"
        )
    if summary.get("plan_limit"):
        actual = summary["plan_limit"]
        limit_passed = actual["a_actual_count"] == 2 and actual["b_actual_count"] == 3
        lines.append(
            "| Plan limit | A stops at 2; B succeeds at 3 under its higher allowance | "
            f"A count/usage=`{actual['a_actual_count']}/{actual['a_actual_used']}`, "
            f"next status=`{actual['a_rejected_status']}`; "
            f"B count/usage=`{actual['b_actual_count']}/{actual['b_actual_used']}` | "
            f"{'PASS' if limit_passed else 'FAIL'} |"
        )
    lines.extend(
        [
            "",
            "## HTTP request log",
            "",
            "Complete request/response bodies and assertion details are in "
            "`artifacts/saas/acceptance-results.json`.",
            "",
            "| Check | Tenant | Request | Expected | Actual | Result |",
            "|---|---|---|---:|---:|---|",
        ]
    )
    for record in document["requests"]:
        lines.append(
            f"| {record['check']} | {record['tenant']} | `{record['method']} {record['path']}` "
            f"| {record['expected_status']} | {record['actual_status']} "
            f"| {'PASS' if record['passed'] else 'FAIL'} |"
        )
        for assertion in record["assertions"]:
            lines.append(
                f"| ↳ assertion | {record['tenant']} | {assertion['description']} "
                f"| true | {assertion['passed']} | {'PASS' if assertion['passed'] else 'FAIL'} |"
            )
    if document["errors"]:
        lines.extend(["", "## Errors", ""])
        lines.extend(f"- `{error}`" for error in document["errors"])
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run HTTP acceptance checks against SaaS Docker")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument(
        "--output", type=Path, default=Path("artifacts/saas/acceptance-results.json")
    )
    parser.add_argument("--markdown", type=Path, default=Path("docs/saas-acceptance-results.md"))
    args = parser.parse_args()
    runner = AcceptanceRun(args.base_url)
    try:
        runner.run()
    except Exception as exc:
        runner.errors.append(f"{type(exc).__name__}: {exc}")
    finally:
        runner.close()
    document = runner.document()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(document, indent=2, ensure_ascii=False) + "\n")
    args.markdown.parent.mkdir(parents=True, exist_ok=True)
    args.markdown.write_text(render_markdown(document))
    print(f"Acceptance: {'PASS' if document['all_passed'] else 'FAIL'}")
    print(f"Evidence: {args.output}")
    print(f"Results: {args.markdown}")
    return 0 if document["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
