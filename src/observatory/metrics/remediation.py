from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime


@dataclass(frozen=True)
class ReleaseCandidate:
    release_id: str
    published_at: datetime | None


@dataclass(frozen=True)
class RemediationResult:
    fixed_release_id: str | None
    fixed_release_at: datetime | None
    signed_delta_seconds: float | None
    classification: str
    patch_available_at_publication: bool | None
    event_observed: bool | None
    censored: bool | None
    censoring_date: datetime | None


def calculate_remediation(
    publication_at: datetime | None,
    candidates: list[ReleaseCandidate],
    observation_end: datetime,
) -> RemediationResult:
    if publication_at is None:
        return RemediationResult(
            None, None, None, "publication_time_unknown", None, None, None, None
        )
    publication_at = publication_at.astimezone(UTC)
    observation_end = observation_end.astimezone(UTC)
    known = [candidate for candidate in candidates if candidate.published_at is not None]
    if candidates and not known:
        return RemediationResult(
            None, None, None, "fixed_release_time_unknown", None, None, None, None
        )
    if not candidates:
        return RemediationResult(
            None,
            None,
            None,
            "no_fixed_release_observed",
            False,
            False,
            True,
            observation_end,
        )
    selected = min(known, key=lambda candidate: candidate.published_at or observation_end)
    fixed_at = selected.published_at
    if fixed_at is None:
        raise ValueError("selected release must have a timestamp")
    fixed_at = fixed_at.astimezone(UTC)
    delta = (fixed_at - publication_at).total_seconds()
    if fixed_at < publication_at:
        return RemediationResult(
            selected.release_id,
            fixed_at,
            delta,
            "fix_before_publication",
            True,
            None,
            None,
            None,
        )
    if fixed_at == publication_at:
        return RemediationResult(
            selected.release_id,
            fixed_at,
            delta,
            "fix_at_publication",
            True,
            None,
            None,
            None,
        )
    return RemediationResult(
        selected.release_id,
        fixed_at,
        delta,
        "fix_after_publication",
        False,
        True,
        False,
        observation_end,
    )
