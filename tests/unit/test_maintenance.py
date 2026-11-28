from __future__ import annotations

from datetime import UTC, datetime

import pytest
from hypothesis import given
from hypothesis import strategies as st
from tests.conftest import commit

from observatory.metrics.maintenance import calculate_maintenance_metrics, normalize_identity

START = datetime(2024, 1, 1, tzinfo=UTC)
END = datetime(2025, 1, 1, tzinfo=UTC)


def test_hhi_for_one_contributor_is_one():
    commits = [commit("a", "2024-02-01T00:00:00Z", "Alice", "alice@example.com")]
    metrics = calculate_maintenance_metrics(commits, START, END)
    assert metrics.hhi == 1
    assert metrics.top_1_share == 1
    assert metrics.contributors_to_50pct == 1


def test_aliases_bots_and_window_boundaries():
    commits = [
        commit("a", "2024-01-01T00:00:00Z", "Alice", "alice@example.com"),
        commit("b", "2024-02-01T00:00:00Z", "Alice", "old@example.com"),
        commit("c", "2024-03-01T00:00:00Z", "Bob", "bob@example.com"),
        commit("d", "2024-04-01T00:00:00Z", "Carol", "carol@example.com"),
        commit(
            "e",
            "2024-05-01T00:00:00Z",
            "dependabot[bot]",
            "dependabot[bot]@users.noreply.github.com",
        ),
        commit("f", "2025-01-01T00:00:00Z", "Future", "future@example.com"),
    ]
    metrics = calculate_maintenance_metrics(
        commits,
        START,
        END,
        identity_map={"alice@example.com": "alice", "old@example.com": "alice"},
    )
    assert metrics.commit_count == 4
    assert metrics.active_contributors == 3
    assert metrics.hhi == pytest.approx(0.375)
    assert metrics.top_1_share == 0.5
    assert metrics.top_5_share == 1
    assert metrics.contributors_to_50pct == 1


def test_empty_window_is_undefined_not_zero():
    metrics = calculate_maintenance_metrics([], START, END)
    assert metrics.commit_count == 0
    assert metrics.hhi is None


def test_merge_policy():
    merge = commit("m", "2024-03-01T00:00:00Z", "Alice", "alice@example.com", ["a" * 40, "b" * 40])
    included = calculate_maintenance_metrics([merge], START, END, merge_policy="include")
    excluded = calculate_maintenance_metrics([merge], START, END, merge_policy="exclude")
    assert included.commit_count == 1
    assert excluded.commit_count == 0


def test_noreply_identity_uses_login_not_numeric_id():
    value = commit("a", "2024-01-01T00:00:00Z", "Alice", "123+alice@users.noreply.github.com")
    identity, method = normalize_identity(value)
    assert identity == "github:alice"
    assert method == "github_noreply"


@given(counts=st.lists(st.integers(min_value=1, max_value=20), min_size=1, max_size=20))
def test_hhi_is_bounded(counts):
    total = sum(counts)
    shares = [count / total for count in counts]
    hhi = sum(share * share for share in shares)
    assert 0 < hhi <= 1
    assert sum(shares) == pytest.approx(1)
