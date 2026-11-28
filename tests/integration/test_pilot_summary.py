from __future__ import annotations

import json

from scripts.summarize_pilot import summarize
from tests.conftest import loaded_seeded_config

from observatory.build import build_study


def test_coverage_summary_describes_observations_without_private_identities(tmp_path):
    config, _ = loaded_seeded_config(tmp_path)
    build_study(config)
    document = summarize(config)
    assert document["sample_size"] == 1
    assert document["canonical_vulnerabilities"] == 4
    assert document["observations"] == 4
    assert document["maintenance_windows"] == 4
    assert document["patch_available_at_publication"] == {
        "true": 1,
        "false": 2,
        "unknown": 1,
    }
    assert document["censored_observations"] == 1
    assert document["fixed_release_timestamp_present"] == 2
    assert document["mapping_status_counts"] == {"needs_validation": 1}
    assert "alice@example.com" not in json.dumps(document)
