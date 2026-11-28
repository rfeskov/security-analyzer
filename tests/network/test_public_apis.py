from __future__ import annotations

import pytest

from observatory.collectors.http import HttpClient
from observatory.schemas import DepsDevVersion, GitHubAdvisory, OSVRecord

pytestmark = pytest.mark.network


def test_public_advisory_and_release_contracts():
    with HttpClient(timeout_seconds=20, retry_attempts=2) as client:
        ghsa = client.get("https://api.github.com/advisories/GHSA-wvqv-fj8w-qmhm")
        osv = client.get("https://api.osv.dev/v1/vulns/GHSA-wvqv-fj8w-qmhm")
        release = client.get("https://api.deps.dev/v3/systems/pypi/packages/django/versions/5.2.17")
    assert GitHubAdvisory.model_validate(ghsa.data).ghsa_id == "GHSA-wvqv-fj8w-qmhm"
    assert OSVRecord.model_validate(osv.data).id == "GHSA-wvqv-fj8w-qmhm"
    assert DepsDevVersion.model_validate(release.data).versionKey.version == "5.2.17"
