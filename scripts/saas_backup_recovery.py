from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from observatory.saas.fixtures import TEST_TOKENS

RTO_TARGET_SECONDS = 300
RPO_TARGET_SECONDS = 300
TENANT = "tenant-a"


def timestamp() -> str:
    return datetime.now(UTC).isoformat()


def parse_timestamp(value: str) -> datetime:
    return datetime.fromisoformat(value)


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


class Experiment:
    def __init__(self, compose_file: Path, project: str, base_url: str, output: Path) -> None:
        if project != "cc-pw78":
            raise ValueError("This destructive demo requires the dedicated project name cc-pw78")
        self.root = Path(__file__).resolve().parents[1]
        self.compose_file = compose_file.resolve()
        self.project = project
        self.output = output
        self.output.mkdir(parents=True, exist_ok=True)
        self.client = httpx.Client(base_url=base_url, timeout=15)
        self.http_evidence: list[dict[str, Any]] = []
        self.commands: list[list[str]] = []

    def close(self) -> None:
        self.client.close()
        write_json(self.output / "http-evidence.json", self.http_evidence)
        write_json(self.output / "commands.json", self.commands)

    def command(self, arguments: list[str]) -> str:
        self.commands.append(arguments)
        result = subprocess.run(  # noqa: S603
            arguments,
            cwd=self.root,
            text=True,
            capture_output=True,
            check=False,
        )
        if result.returncode:
            raise RuntimeError(
                f"Command failed ({result.returncode}): {' '.join(arguments)}\n"
                f"{result.stdout}\n{result.stderr}"
            )
        return result.stdout

    def compose(self, *arguments: str) -> str:
        return self.command(
            [
                "docker",
                "compose",
                "--project-name",
                self.project,
                "--file",
                str(self.compose_file),
                *arguments,
            ]
        )

    def wait_healthy(self) -> None:
        for _ in range(90):
            try:
                response = self.client.get("/health")
                if response.status_code == 200 and response.json().get("status") == "ok":
                    return
            except httpx.HTTPError:
                pass
            time.sleep(1)
        raise RuntimeError("SaaS container did not become healthy within 90 seconds")

    def api(
        self,
        method: str,
        path: str,
        expected: int,
        body: dict[str, Any] | None = None,
    ) -> Any:
        response = self.client.request(
            method,
            path,
            headers={"Authorization": f"Bearer {TEST_TOKENS[TENANT]}"},
            json=body,
        )
        try:
            response_body = response.json()
        except json.JSONDecodeError:
            response_body = response.text
        self.http_evidence.append(
            {
                "captured_at": timestamp(),
                "tenant": TENANT,
                "method": method,
                "path": path,
                "request": body,
                "expected_status": expected,
                "actual_status": response.status_code,
                "response": response_body,
                "authorization_header_recorded": False,
            }
        )
        if response.status_code != expected:
            raise RuntimeError(
                f"{method} {path}: expected {expected}, got {response.status_code}: {response_body}"
            )
        return response_body

    def create_project(self, name: str) -> dict[str, Any]:
        return self.api("POST", "/api/v1/projects", 201, {"name": name})

    def project_list(self) -> list[dict[str, Any]]:
        records = self.api("GET", "/api/v1/projects", 200)
        return sorted(records, key=lambda record: (record["created_at"], record["id"]))

    def run(self) -> None:
        for generated in self.output.glob("*.json"):
            generated.unlink()
        backup_dir = self.output / "backup"
        backup_dir.mkdir(parents=True, exist_ok=True)
        for generated in backup_dir.glob("saas-snapshot*"):
            generated.unlink()

        self.compose("down", "--volumes", "--remove-orphans")
        self.compose("up", "--build", "--detach")
        self.wait_healthy()

        original = [self.create_project(f"lab78-before-{index:02d}") for index in range(1, 6)]
        before_backup = self.project_list()
        require(len(before_backup) == 5, "Expected five records before backup")
        require(
            {record["id"] for record in before_backup} == {record["id"] for record in original},
            "Pre-backup IDs differ from created records",
        )
        write_json(
            self.output / "records-before-backup.json",
            {"captured_at": timestamp(), "count": 5, "records": before_backup},
        )

        container_suffix = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%f")
        container_backup = f"/app/data/saas-snapshot-{container_suffix}.sqlite"
        self.compose(
            "exec",
            "-T",
            "app",
            "/opt/venv/bin/python",
            "-m",
            "observatory.cli",
            "saas-backup",
            "--database",
            "/app/data/saas.sqlite",
            "--output",
            container_backup,
        )
        container_id = self.compose("ps", "-q", "app").strip()
        host_backup = backup_dir / "saas-snapshot.sqlite"
        host_manifest = backup_dir / "backup-manifest.json"
        self.command(["docker", "cp", f"{container_id}:{container_backup}", str(host_backup)])
        self.command(
            [
                "docker",
                "cp",
                f"{container_id}:{container_backup}.manifest.json",
                str(host_manifest),
            ]
        )
        self.compose(
            "exec",
            "-T",
            "app",
            "rm",
            "-f",
            container_backup,
            f"{container_backup}.manifest.json",
        )
        manifest = json.loads(host_manifest.read_text())
        digest = hashlib.sha256(host_backup.read_bytes()).hexdigest()
        require(digest == manifest["backup_sha256"], "Copied backup hash mismatch")
        snapshot_at = manifest["snapshot_at"]

        post_backup = [self.create_project("lab78-after-06"), self.create_project("lab78-after-07")]
        before_failure = self.project_list()
        require(len(before_failure) == 7, "Expected seven records before failure")
        write_json(
            self.output / "records-before-failure.json",
            {
                "captured_at": timestamp(),
                "count": 7,
                "records": before_failure,
                "post_backup_record_ids": [record["id"] for record in post_backup],
            },
        )

        failure_started_at = timestamp()
        recovery_timer = time.monotonic()
        self.compose("stop", "app")
        self.compose("rm", "--force", "app")
        working_volume = f"{self.project}_saas-data"
        volume = json.loads(self.command(["docker", "volume", "inspect", working_volume]))[0]
        require(
            volume["Labels"].get("com.docker.compose.project") == self.project,
            "Refusing to remove a volume outside cc-pw78",
        )
        self.command(["docker", "volume", "rm", working_volume])
        self.compose("up", "--detach", "app")
        self.wait_healthy()
        empty_records = self.project_list()
        require(empty_records == [], "Projects remain after clean-volume failure")
        unavailable = [
            {
                "id": record["id"],
                "status": 404,
                "response": self.api("GET", f"/api/v1/projects/{record['id']}", 404),
            }
            for record in before_failure
        ]
        failure_unavailable_verified_at = timestamp()
        write_json(
            self.output / "records-after-failure.json",
            {
                "captured_at": failure_unavailable_verified_at,
                "count": 0,
                "records": empty_records,
                "unavailable_previous_records": unavailable,
                "working_volume_removed": working_volume,
            },
        )

        self.compose("stop", "app")
        mount = f"{host_backup.resolve()}:/backup/saas-snapshot.sqlite:ro"
        self.compose(
            "run",
            "--rm",
            "--no-deps",
            "--volume",
            mount,
            "app",
            "saas-restore",
            "--backup",
            "/backup/saas-snapshot.sqlite",
            "--database",
            "/app/data/saas.sqlite",
            "--replace",
        )
        restore_completed_at = timestamp()
        self.compose("up", "--detach", "app")
        self.wait_healthy()
        restored = self.project_list()
        require(restored == before_backup, "Restored content differs from pre-backup records")
        absent_post_backup = [
            {
                "id": record["id"],
                "status": 404,
                "response": self.api("GET", f"/api/v1/projects/{record['id']}", 404),
            }
            for record in post_backup
        ]
        read_verified_at = timestamp()
        write_json(
            self.output / "records-after-restore.json",
            {
                "captured_at": read_verified_at,
                "count": 5,
                "records": restored,
                "content_matches_pre_backup": True,
                "absent_post_backup_records": absent_post_backup,
                "clean_data_store_used": True,
            },
        )

        new_record = self.create_project("lab78-after-recovery-08")
        read_back = self.api("GET", f"/api/v1/projects/{new_record['id']}", 200)
        require(read_back == new_record, "New record read-back differs from creation response")
        after_write = self.project_list()
        require(len(after_write) == 6, "Expected six records after post-recovery write")
        recovery_verified_at = timestamp()
        recovery_seconds = time.monotonic() - recovery_timer
        loss_window_seconds = (
            parse_timestamp(failure_started_at) - parse_timestamp(snapshot_at)
        ).total_seconds()
        write_json(
            self.output / "records-after-write.json",
            {
                "captured_at": recovery_verified_at,
                "created_record": new_record,
                "read_back_record": read_back,
                "write_and_read_verified": True,
                "count": 6,
                "records": after_write,
            },
        )
        results = {
            "schema_version": "saas-recovery-results-v1",
            "all_checks_passed": True,
            "snapshot_at": snapshot_at,
            "backup_completed_at": manifest["completed_at"],
            "failure_started_at": failure_started_at,
            "failure_unavailable_verified_at": failure_unavailable_verified_at,
            "restore_completed_at": restore_completed_at,
            "read_verified_at": read_verified_at,
            "recovery_verified_at": recovery_verified_at,
            "recovery_time_seconds": round(recovery_seconds, 3),
            "data_loss_window_seconds": round(loss_window_seconds, 3),
            "rto_target_seconds": RTO_TARGET_SECONDS,
            "rpo_target_seconds": RPO_TARGET_SECONDS,
            "rto_met": recovery_seconds <= RTO_TARGET_SECONDS,
            "rpo_met": loss_window_seconds <= RPO_TARGET_SECONDS,
            "records_before_backup": 5,
            "records_before_failure": 7,
            "records_unavailable_after_failure": 7,
            "original_records_recovered": 5,
            "recovered_content_matches": True,
            "actual_lost_records": 2,
            "lost_record_ids": [record["id"] for record in post_backup],
            "new_record_write_verified": True,
            "new_record_id": new_record["id"],
            "backup_sha256": digest,
            "backup_location": str(host_backup.relative_to(self.root)),
            "working_volume_removed": working_volume,
        }
        write_json(self.output / "recovery-results.json", results)
        print(json.dumps(results, indent=2))


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the Practical Works 7–8 Docker experiment")
    parser.add_argument("--compose-file", type=Path, default=Path("compose.saas.yaml"))
    parser.add_argument("--project", default="cc-pw78")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--output", type=Path, default=Path("artifacts/saas78"))
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    experiment = Experiment(
        args.compose_file,
        args.project,
        args.base_url,
        (root / args.output).resolve(),
    )
    try:
        experiment.run()
    finally:
        experiment.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
