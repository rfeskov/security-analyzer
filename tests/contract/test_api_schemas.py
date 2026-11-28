from __future__ import annotations

from pathlib import Path

import pytest

from observatory.normalization.advisories import aliases_for, fixed_versions
from observatory.schemas import DepsDevVersion, GitHubAdvisory, GitHubVulnerability, OSVRecord

FIXTURES = Path(__file__).parents[1] / "fixtures" / "api"


def test_django_contract_has_multiple_fixed_branches():
    ghsa = GitHubAdvisory.model_validate_json((FIXTURES / "django-ghsa.json").read_bytes())
    osv = OSVRecord.model_validate_json((FIXTURES / "django-osv.json").read_bytes())
    release = DepsDevVersion.model_validate_json((FIXTURES / "django-release.json").read_bytes())
    assert fixed_versions(ghsa, osv, "pkg:pypi/django") == {"5.2.17", "6.0.8"}
    assert "CVE-2026-15307" in aliases_for(ghsa, osv)
    assert release.publishedAt is not None
    assert release.relatedProjects[0].relationProvenance == "UNVERIFIED_METADATA"


def test_fixed_event_is_excluded_from_vulnerable_versions():
    osv = OSVRecord.model_validate_json((FIXTURES / "django-osv.json").read_bytes())
    events = osv.affected[0].ranges[0].events
    fixed = next(event.fixed for event in events if event.fixed)
    introduced = next(event.introduced for event in events if event.introduced is not None)
    assert introduced == "0"
    assert fixed == "5.2.17"
    assert fixed not in osv.affected[0].versions


@pytest.mark.parametrize("ecosystem", ["npm", "Go", "Maven"])
def test_unsupported_osv_ecosystems_are_not_queried_as_pypi(ecosystem):
    ghsa = GitHubAdvisory.model_validate_json((FIXTURES / "django-ghsa.json").read_bytes())
    osv = OSVRecord.model_validate_json((FIXTURES / "django-osv.json").read_bytes())
    ghsa.vulnerabilities = []
    osv.affected[0].package.ecosystem = ecosystem
    assert fixed_versions(ghsa, osv, "pkg:pypi/django") == {"6.0.8"}


def test_cross_ecosystem_github_ranges_are_ignored_for_pypi():
    ghsa = GitHubAdvisory.model_validate_json((FIXTURES / "django-ghsa.json").read_bytes())
    expected = fixed_versions(ghsa, None, "pkg:pypi/django")
    ghsa.vulnerabilities.append(
        GitHubVulnerability.model_validate(
            {
                "package": {"ecosystem": "rust", "name": "django-rust"},
                "vulnerable_version_range": "< 1.0.0",
                "first_patched_version": "1.0.0",
                "vulnerable_functions": [],
            }
        )
    )
    assert fixed_versions(ghsa, None, "pkg:pypi/django") == expected
