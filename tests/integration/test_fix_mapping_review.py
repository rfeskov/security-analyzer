from __future__ import annotations

from datetime import timedelta

from scripts.review_fix_mappings import evaluate_observation, should_review
from tests.conftest import loaded_seeded_config

from observatory.build import build_study
from observatory.storage.database import session_scope
from observatory.storage.models import FixObservation


def test_consistency_review_distinguishes_fixed_unknown_and_unfixed(tmp_path):
    config, _ = loaded_seeded_config(tmp_path)
    build_study(config)
    with session_scope(config.database, read_only=True) as session:
        observations = {row.vulnerability_id: row for row in session.query(FixObservation).all()}
        assert evaluate_observation(session, observations["CVE-2024-0001"])["label"] == "correct"
        assert evaluate_observation(session, observations["CVE-2024-0002"])["label"] == "correct"
        assert evaluate_observation(session, observations["CVE-2024-0003"])["label"] == "uncertain"
        assert evaluate_observation(session, observations["CVE-2024-0004"])["label"] == "correct"


def test_consistency_review_detects_timestamp_mismatch(tmp_path):
    config, _ = loaded_seeded_config(tmp_path)
    build_study(config)
    with session_scope(config.database) as session:
        observation = (
            session.query(FixObservation)
            .filter(FixObservation.vulnerability_id == "CVE-2024-0002")
            .one()
        )
        observation.fixed_release_at += timedelta(seconds=1)
        result = evaluate_observation(session, observation)
        assert result["label"] == "incorrect"
        assert result["error_type"] == "incorrect_release_timestamp"


def test_existing_labels_are_not_recomputed_by_default():
    assert should_review({"label": "correct"}, False) is False
    assert should_review({"label": "uncertain"}, False) is False
    assert should_review({"label": "correct"}, True) is True
    assert should_review({"label": ""}, False) is True
