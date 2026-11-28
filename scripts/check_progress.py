from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

STATUSES = {"pending", "in_progress", "done"}
ACTIVE_STATUSES = {"in_progress", "done"}


class RoadmapError(Exception):
    pass


@dataclass(frozen=True)
class Milestone:
    id: str
    title: str
    status: str
    depends_on: tuple[str, ...]
    evidence: tuple[str, ...]
    runtime_evidence: tuple[str, ...]
    production_gate: bool
    verification_required: tuple[str, ...]
    verification_records: dict[str, str]


def load_document(path: Path) -> dict[str, Any]:
    try:
        document = yaml.safe_load(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise RoadmapError(f"Cannot read roadmap {path}: {exc}") from exc
    if not isinstance(document, dict):
        raise RoadmapError("Roadmap root must be a mapping")
    return document


def parse_document(document: dict[str, Any]) -> tuple[list[Milestone], str | None]:
    if document.get("version") != 1:
        raise RoadmapError("Only roadmap version 1 is supported")
    raw_milestones = document.get("milestones")
    if not isinstance(raw_milestones, list) or not raw_milestones:
        raise RoadmapError("Roadmap must contain a non-empty milestones list")
    milestones: list[Milestone] = []
    seen: set[str] = set()
    for index, raw in enumerate(raw_milestones):
        if not isinstance(raw, dict):
            raise RoadmapError(f"Milestone {index} must be a mapping")
        milestone_id = _required_string(raw, "id", index)
        if milestone_id in seen:
            raise RoadmapError(f"Duplicate milestone id: {milestone_id}")
        seen.add(milestone_id)
        title = _required_string(raw, "title", index)
        status = _required_string(raw, "status", index)
        if status not in STATUSES:
            raise RoadmapError(f"Invalid status {status!r} for {milestone_id}")
        production_gate, verification_required, verification_records = _production_verification(
            raw, milestone_id
        )
        milestones.append(
            Milestone(
                id=milestone_id,
                title=title,
                status=status,
                depends_on=_string_tuple(raw.get("depends_on"), "depends_on", milestone_id),
                evidence=_string_tuple(raw.get("evidence"), "evidence", milestone_id),
                runtime_evidence=_string_tuple(
                    raw.get("runtime_evidence"), "runtime_evidence", milestone_id
                ),
                production_gate=production_gate,
                verification_required=verification_required,
                verification_records=verification_records,
            )
        )
    next_milestone = document.get("next_milestone")
    if next_milestone is not None and (not isinstance(next_milestone, str) or not next_milestone):
        raise RoadmapError("next_milestone must be a non-empty string or null")
    return milestones, next_milestone


def validate_roadmap(document: dict[str, Any], root: Path) -> list[Milestone]:
    milestones, next_milestone = parse_document(document)
    by_id = {milestone.id: milestone for milestone in milestones}
    if next_milestone is None:
        if any(milestone.status != "done" for milestone in milestones):
            raise RoadmapError("next_milestone can be null only when all milestones are done")
    elif next_milestone not in by_id:
        raise RoadmapError(f"Unknown next_milestone: {next_milestone}")
    elif by_id[next_milestone].status == "done":
        raise RoadmapError("next_milestone must not be done")
    active = [milestone.id for milestone in milestones if milestone.status == "in_progress"]
    if len(active) > 1:
        raise RoadmapError(f"Only one in_progress milestone is allowed: {', '.join(active)}")
    for milestone in milestones:
        for dependency in milestone.depends_on:
            if dependency not in by_id:
                raise RoadmapError(f"Unknown dependency {dependency} for {milestone.id}")
            if milestone.status in ACTIVE_STATUSES and by_id[dependency].status != "done":
                raise RoadmapError(f"{milestone.id} depends on unfinished milestone {dependency}")
        if milestone.status == "done" and not milestone.evidence:
            raise RoadmapError(f"Done milestone {milestone.id} requires evidence")
        if milestone.status == "done" and milestone.production_gate:
            missing = [
                key
                for key in milestone.verification_required
                if not milestone.verification_records.get(key)
            ]
            if missing:
                raise RoadmapError(
                    f"Done production gate {milestone.id} missing verification: "
                    + ", ".join(missing)
                )
        for evidence in milestone.evidence:
            _evidence_path(root, evidence, required=True)
        for evidence in milestone.runtime_evidence:
            _evidence_path(root, evidence, required=False)
    _check_cycles(milestones)
    return milestones


def render_report(document: dict[str, Any], milestones: list[Milestone], root: Path) -> str:
    by_id = {milestone.id: milestone for milestone in milestones}
    done = sum(milestone.status == "done" for milestone in milestones)
    percent = done * 100 // len(milestones)
    next_id = document["next_milestone"]
    lines = [
        f"Progress: {done}/{len(milestones)} milestones done ({percent}%)",
        (
            "Next: none — all milestones complete"
            if next_id is None
            else f"Next: {next_id} — {by_id[next_id].title}"
        ),
        "",
    ]
    markers = {"done": "[x]", "in_progress": "[>]", "pending": "[ ]"}
    for milestone in milestones:
        runtime = ""
        if milestone.runtime_evidence:
            present = sum((root / value).exists() for value in milestone.runtime_evidence)
            runtime = f" · runtime evidence {present}/{len(milestone.runtime_evidence)}"
        production = ""
        if milestone.production_gate:
            present = sum(
                bool(milestone.verification_records.get(key))
                for key in milestone.verification_required
            )
            production = (
                f" · production verification {present}/{len(milestone.verification_required)}"
            )
        lines.append(
            f"{markers[milestone.status]} {milestone.id}: {milestone.title}{runtime}{production}"
        )
    return "\n".join(lines)


def _production_verification(
    raw: dict[str, Any], milestone_id: str
) -> tuple[bool, tuple[str, ...], dict[str, str]]:
    production_gate = raw.get("production_gate", False)
    if not isinstance(production_gate, bool):
        raise RoadmapError(f"production_gate for {milestone_id} must be boolean")
    verification = raw.get("verification")
    if not production_gate:
        if verification not in (None, {}):
            raise RoadmapError(f"Non-production milestone {milestone_id} has verification")
        return False, (), {}
    if not isinstance(verification, dict):
        raise RoadmapError(f"Production gate {milestone_id} requires verification mapping")
    required = _string_tuple(verification.get("required"), "verification.required", milestone_id)
    if not required:
        raise RoadmapError(f"Production gate {milestone_id} requires verification records")
    if len(required) != len(set(required)):
        raise RoadmapError(f"Duplicate verification requirement for {milestone_id}")
    if "verified_at" not in required:
        raise RoadmapError(f"Production gate {milestone_id} requires verified_at")
    raw_records = verification.get("records", {})
    if not isinstance(raw_records, dict):
        raise RoadmapError(f"verification.records for {milestone_id} must be a mapping")
    records: dict[str, str] = {}
    for key, value in raw_records.items():
        if key not in required:
            raise RoadmapError(f"Unknown verification record {key} for {milestone_id}")
        if value is not None and not isinstance(value, str):
            raise RoadmapError(f"Verification record {key} for {milestone_id} must be a string")
        if value:
            records[key] = value
    return True, required, records


def _required_string(raw: dict[str, Any], key: str, index: int) -> str:
    value = raw.get(key)
    if not isinstance(value, str) or not value.strip():
        raise RoadmapError(f"Milestone {index} requires non-empty {key}")
    return value.strip()


def _string_tuple(value: Any, field: str, milestone_id: str) -> tuple[str, ...]:
    if value is None:
        return ()
    if not isinstance(value, list) or any(not isinstance(item, str) or not item for item in value):
        raise RoadmapError(f"{field} for {milestone_id} must be a list of strings")
    return tuple(value)


def _evidence_path(root: Path, value: str, required: bool) -> Path:
    relative = Path(value)
    if relative.is_absolute():
        raise RoadmapError(f"Evidence path must be relative: {value}")
    resolved_root = root.resolve()
    candidate = (root / relative).resolve()
    if not candidate.is_relative_to(resolved_root):
        raise RoadmapError(f"Evidence path escapes project root: {value}")
    if required and not candidate.exists():
        raise RoadmapError(f"Missing evidence: {value}")
    return candidate


def _check_cycles(milestones: list[Milestone]) -> None:
    by_id = {milestone.id: milestone for milestone in milestones}
    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(milestone_id: str) -> None:
        if milestone_id in visiting:
            raise RoadmapError(f"Dependency cycle includes {milestone_id}")
        if milestone_id in visited:
            return
        visiting.add(milestone_id)
        for dependency in by_id[milestone_id].depends_on:
            visit(dependency)
        visiting.remove(milestone_id)
        visited.add(milestone_id)

    for milestone in milestones:
        visit(milestone.id)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate and display project roadmap progress")
    parser.add_argument("roadmap", nargs="?", default="roadmap.yaml")
    parser.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args(argv)
    root = args.root.resolve()
    try:
        document = load_document(root / args.roadmap)
        milestones = validate_roadmap(document, root)
        print(render_report(document, milestones, root))
    except RoadmapError as exc:
        print(f"Roadmap error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
