from __future__ import annotations

from datetime import UTC, datetime

from observatory.metrics.remediation import ReleaseCandidate, calculate_remediation

PUBLICATION = datetime(2024, 6, 1, 12, tzinfo=UTC)
END = datetime(2024, 12, 31, tzinfo=UTC)


def test_fix_before_publication_is_not_negative_duration_event():
    result = calculate_remediation(
        PUBLICATION,
        [ReleaseCandidate("release", datetime(2024, 6, 1, 10, tzinfo=UTC))],
        END,
    )
    assert result.classification == "fix_before_publication"
    assert result.signed_delta_seconds == -7200
    assert result.patch_available_at_publication is True
    assert result.event_observed is None
    assert result.censored is None


def test_fix_after_publication_has_positive_delay():
    result = calculate_remediation(
        PUBLICATION,
        [ReleaseCandidate("release", datetime(2024, 6, 3, 12, tzinfo=UTC))],
        END,
    )
    assert result.classification == "fix_after_publication"
    assert result.signed_delta_seconds == 172800
    assert result.event_observed is True
    assert result.censored is False


def test_unfixed_is_right_censored():
    result = calculate_remediation(PUBLICATION, [], END)
    assert result.classification == "no_fixed_release_observed"
    assert result.event_observed is False
    assert result.censored is True
    assert result.censoring_date == END


def test_unknown_timestamp_is_not_zero_delay():
    result = calculate_remediation(PUBLICATION, [ReleaseCandidate("release", None)], END)
    assert result.classification == "fixed_release_time_unknown"
    assert result.signed_delta_seconds is None
    assert result.censored is None


def test_earliest_verified_release_is_selected_across_branches():
    result = calculate_remediation(
        PUBLICATION,
        [
            ReleaseCandidate("later", datetime(2024, 6, 5, tzinfo=UTC)),
            ReleaseCandidate("earlier", datetime(2024, 6, 2, tzinfo=UTC)),
        ],
        END,
    )
    assert result.fixed_release_id == "earlier"


def test_missing_publication_is_unknown():
    result = calculate_remediation(None, [], END)
    assert result.classification == "publication_time_unknown"
    assert result.patch_available_at_publication is None
