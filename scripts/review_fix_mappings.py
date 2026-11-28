from __future__ import annotations

import argparse
import csv
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from observatory.config import load_config
from observatory.storage.database import session_scope
from observatory.storage.models import (
    AffectedRange,
    FixObservation,
    Project,
    Release,
)


def evaluate_observation(
    session: Any,
    observation: FixObservation,
) -> dict[str, str]:
    project = session.get(Project, observation.project_id)
    ranges = (
        session.query(AffectedRange)
        .filter(
            AffectedRange.vulnerability_id == observation.vulnerability_id,
            AffectedRange.package_purl == project.package_purl,
        )
        .all()
    )
    fixed_versions = sorted({value.fixed_version for value in ranges if value.fixed_version})
    if not fixed_versions:
        return {
            "label": "uncertain",
            "error_type": "",
            "notes": (
                "No fixed version is present in the collected sources; "
                "absence of evidence is not proof that no fix exists."
            ),
        }
    releases = (
        session.query(Release)
        .filter(
            Release.package_purl == project.package_purl,
            Release.version.in_(fixed_versions),
        )
        .all()
    )
    known = [release for release in releases if release.registry_published_at is not None]
    if known:
        selected = min(known, key=lambda release: release.registry_published_at)
        if observation.fixed_release_id != selected.id:
            return {
                "label": "incorrect",
                "error_type": "incorrect_fixed_version",
                "notes": (
                    f"Selected release {observation.fixed_release_id} is not "
                    f"the earliest verified fixed release {selected.id}."
                ),
            }
        if observation.fixed_release_at != selected.registry_published_at:
            return {
                "label": "incorrect",
                "error_type": "incorrect_release_timestamp",
                "notes": "Observation timestamp differs from deps.dev registry publishedAt.",
            }
        if observation.publication_at is not None:
            expected_delta = (
                selected.registry_published_at - observation.publication_at
            ).total_seconds()
            if expected_delta != observation.signed_release_delta_seconds:
                return {
                    "label": "incorrect",
                    "error_type": "incorrect_release_timestamp",
                    "notes": (
                        f"Signed delta mismatch: expected {expected_delta}, "
                        f"stored {observation.signed_release_delta_seconds}."
                    ),
                }
            expected_class = (
                "fix_before_publication"
                if expected_delta < 0
                else "fix_at_publication"
                if expected_delta == 0
                else "fix_after_publication"
            )
            if observation.classification != expected_class:
                return {
                    "label": "incorrect",
                    "error_type": "incorrect_release_timestamp",
                    "notes": f"Expected {expected_class}, stored {observation.classification}.",
                }
        return {
            "label": "correct",
            "error_type": "",
            "notes": (
                "Fixed version, earliest verified release, publishedAt, signed delta "
                "and classification are consistent with GHSA/OSV/deps.dev evidence."
            ),
        }
    if observation.classification == "fixed_release_time_unknown":
        return {
            "label": "correct",
            "error_type": "",
            "notes": (
                "Fixed versions are identified, but no registry timestamp is available; "
                "unknown-time classification is appropriate and is not zero-delay remediation."
            ),
        }
    return {
        "label": "incorrect",
        "error_type": "incorrect_release_timestamp",
        "notes": (
            "No fixed release has a timestamp, but the observation is not "
            "classified as fixed_release_time_unknown."
        ),
    }


def should_review(row: dict[str, str], recompute: bool) -> bool:
    return recompute or not bool(row["label"])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Agent-assisted consistency review of remediation mappings"
    )
    parser.add_argument("--config", type=Path, default=Path("configs/pypi-pilot-study.yaml"))
    parser.add_argument("--reviewer-id", default="kimi-code")
    parser.add_argument("--recompute", action="store_true")
    args = parser.parse_args(argv)
    config = load_config(args.config)
    path = config.root / config.data.storage.validation_dir / "fix-mapping-review.csv"
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        fields = reader.fieldnames
        if fields is None:
            raise ValueError("Fix mapping review CSV has no header")
        rows = list(reader)
    timestamp = datetime.now(UTC).isoformat()
    with session_scope(config.database, read_only=True) as session:
        for row in rows:
            if not should_review(row, args.recompute):
                continue
            observation = session.get(FixObservation, row["observation_id"])
            if observation is None:
                row.update(
                    {
                        "label": "incorrect",
                        "error_type": "incorrect_vulnerability_mapping",
                        "notes": "Selected observation is absent from the normalized database.",
                    }
                )
            else:
                result = evaluate_observation(session, observation)
                row.update(result)
            row["reviewer_id"] = args.reviewer_id
            row["reviewer_type"] = "agent"
            row["validated_at"] = timestamp
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    print(f"Agent-assisted fix-mapping review completed: {len(rows)} rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
