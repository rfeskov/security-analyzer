from __future__ import annotations

from tests.conftest import advisory, osv, write_study_config

from observatory.build import build_study
from observatory.config import load_config
from observatory.storage.database import session_scope
from observatory.storage.models import Exclusion, FixObservation
from observatory.storage.raw import RawStore


def test_withdrawn_advisory_is_retained_but_not_an_observation(tmp_path):
    config = load_config(write_study_config(tmp_path, "https://example.invalid/demo"))
    store = RawStore.start(config.raw_dir, config.fingerprint)
    withdrawn = advisory("GHSA-WITHDRAWN-1", "CVE-2024-9999", "1.0.1")
    withdrawn["withdrawn_at"] = "2024-06-02T00:00:00Z"
    store.put_json(
        record_type="ghsa_advisory",
        project_id="demo",
        source_id="GHSA-WITHDRAWN-1",
        source_url="https://api.github.com/advisories/GHSA-WITHDRAWN-1",
        value=withdrawn,
        http_status=200,
    )
    store.put_json(
        record_type="osv_advisory",
        project_id="demo",
        source_id="GHSA-WITHDRAWN-1",
        source_url="https://api.osv.dev/v1/vulns/GHSA-WITHDRAWN-1",
        value=osv("GHSA-WITHDRAWN-1", "CVE-2024-9999", "1.0.1"),
        http_status=200,
    )
    result = build_study(config)
    assert result.vulnerabilities == 1
    assert result.observations == 0
    with session_scope(config.database) as session:
        assert session.query(FixObservation).count() == 0
        exclusion = session.query(Exclusion).one()
        assert exclusion.reason_code == "advisory_withdrawn"
