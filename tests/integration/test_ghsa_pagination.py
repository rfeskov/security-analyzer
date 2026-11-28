from __future__ import annotations

import respx
from httpx import Response
from tests.conftest import advisory, write_study_config

from observatory.collectors.ghsa import collect_ghsa
from observatory.collectors.http import HttpClient
from observatory.config import load_config
from observatory.storage.raw import RawStore


@respx.mock(assert_all_called=True)
def test_package_advisories_follow_cursor_and_resume(tmp_path, respx_mock):
    config = load_config(write_study_config(tmp_path, "https://example.invalid/demo"))
    project = config.sample[0]
    first_page = respx_mock.get("https://api.github.com/advisories").mock(
        side_effect=[
            Response(
                200,
                json=[advisory("GHSA-PRE-0001", "CVE-2024-0001", "1.0.1")],
                headers={"Link": '<https://api.github.com/advisories?after=cursor>; rel="next"'},
            ),
            Response(200, json=[advisory("GHSA-POST-0002", "CVE-2024-0002", "1.0.2")]),
        ]
    )
    store = RawStore.start(config.raw_dir, config.fingerprint)
    with HttpClient(timeout_seconds=1, retry_attempts=1) as client:
        collected = collect_ghsa(client, store, config, project)
    assert [item.advisory.ghsa_id for item in collected] == ["GHSA-PRE-0001", "GHSA-POST-0002"]
    assert first_page.call_count == 2

    with HttpClient(timeout_seconds=1, retry_attempts=1) as client:
        resumed = collect_ghsa(client, store, config, project)
    assert len(resumed) == 2
    assert first_page.call_count == 2
