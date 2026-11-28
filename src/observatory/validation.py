from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from observatory.config import LoadedConfig
from observatory.errors import SnapshotError
from observatory.storage.database import session_scope
from observatory.storage.models import (
    Evidence,
    Exclusion,
    FixObservation,
    Project,
    ProjectWindow,
    Release,
)
from observatory.storage.raw import latest_snapshot


@dataclass(frozen=True)
class ValidationResult:
    path: Path
    errors: int
    warnings: int


def collect_validation(config: LoadedConfig) -> dict:
    if not config.database.exists():
        raise SnapshotError(f"Database does not exist: {config.database}; run obs build first")
    _, raw_entries = latest_snapshot(config.raw_dir, verify=False)
    known_hashes = {entry.sha256 for entry in raw_entries}
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    with session_scope(config.database, read_only=True) as session:
        for project in session.query(Project).order_by(Project.id):
            if project.mapping_status != "validated":
                warnings.append(
                    {
                        "code": "repository_mapping_unvalidated",
                        "entity": project.id,
                        "detail": f"Current status: {project.mapping_status}",
                    }
                )
        for release in session.query(Release).order_by(Release.id):
            if release.repository_relation_provenance == "UNVERIFIED_METADATA":
                warnings.append(
                    {
                        "code": "release_repository_unverified",
                        "entity": release.id,
                        "detail": f"{release.package_purl}@{release.version}",
                    }
                )
        evidence_entities = {
            (row.entity_type, row.entity_id) for row in session.query(Evidence).all()
        }
        for row in session.query(Evidence).all():
            if row.raw_object_sha256 not in known_hashes:
                errors.append(
                    {
                        "code": "evidence_raw_object_missing",
                        "entity": row.entity_id,
                        "detail": row.raw_object_sha256,
                    }
                )
        for observation in session.query(FixObservation).order_by(FixObservation.id):
            key = ("fix_observation", observation.id)
            if key not in evidence_entities:
                errors.append(
                    {
                        "code": "observation_evidence_missing",
                        "entity": observation.id,
                        "detail": observation.classification,
                    }
                )
            delta = observation.signed_release_delta_seconds
            expected_signs = {
                "fix_before_publication": lambda value: value is not None and value < 0,
                "fix_at_publication": lambda value: value == 0,
                "fix_after_publication": lambda value: value is not None and value > 0,
            }
            if observation.classification in expected_signs and not expected_signs[
                observation.classification
            ](delta):
                errors.append(
                    {
                        "code": "invalid_timeline",
                        "entity": observation.id,
                        "detail": f"{observation.classification}: delta={delta}",
                    }
                )
            if observation.censored is True and observation.event_observed is not False:
                errors.append(
                    {
                        "code": "invalid_censoring",
                        "entity": observation.id,
                        "detail": "Censored observation must not have an observed event",
                    }
                )
            if observation.classification in {"fix_before_publication", "fix_at_publication"} and (
                observation.event_observed is not None or observation.censored is not None
            ):
                errors.append(
                    {
                        "code": "pre_publication_in_risk_set",
                        "entity": observation.id,
                        "detail": (
                            "Pre/at-publication fixes are not post-publication "
                            "survival observations"
                        ),
                    }
                )
            if observation.classification == "no_fixed_release_observed" and not (
                observation.censored is True and observation.censoring_date is not None
            ):
                errors.append(
                    {
                        "code": "unfixed_not_censored",
                        "entity": observation.id,
                        "detail": "No observed fixed release requires a censoring date",
                    }
                )
            if observation.classification == "fixed_release_time_unknown":
                warnings.append(
                    {
                        "code": "fixed_release_time_unknown",
                        "entity": observation.id,
                        "detail": "Fixed versions exist but release timestamps are unavailable",
                    }
                )
        for window in session.query(ProjectWindow).order_by(ProjectWindow.id):
            if window.window_end <= window.window_start:
                errors.append(
                    {
                        "code": "invalid_exposure_window",
                        "entity": window.id,
                        "detail": "Window end must be after start",
                    }
                )
            for field in ("hhi", "top_1_share", "top_5_share"):
                value = getattr(window, field)
                if value is not None and not 0 <= value <= 1:
                    errors.append(
                        {
                            "code": "metric_out_of_range",
                            "entity": window.id,
                            "detail": f"{field}={value}",
                        }
                    )
            if (window.commit_count == 0) != (window.hhi is None):
                errors.append(
                    {
                        "code": "empty_window_metric_mismatch",
                        "entity": window.id,
                        "detail": f"commit_count={window.commit_count}, hhi={window.hhi}",
                    }
                )
            if window.commit_count == 0:
                warnings.append(
                    {
                        "code": "empty_exposure_window",
                        "entity": window.id,
                        "detail": "No included commits in the exposure window",
                    }
                )
        exclusion_counts = Counter(row.reason_code for row in session.query(Exclusion).all())
        for reason, count in sorted(exclusion_counts.items()):
            warnings.append(
                {
                    "code": "observation_excluded",
                    "entity": reason,
                    "detail": f"{count} exclusion(s)",
                }
            )
    return {
        "schema_version": 1,
        "status": "failed" if errors else "passed_with_warnings" if warnings else "passed",
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }


def validate_study(config: LoadedConfig) -> ValidationResult:
    document = collect_validation(config)
    destination = config.reports_dir / "validation.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return ValidationResult(destination, document["error_count"], document["warning_count"])
