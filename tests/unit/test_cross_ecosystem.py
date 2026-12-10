from __future__ import annotations

from scripts.check_cross_ecosystem_advisories import build_cases, registry_entries, resolve_cases
from tests.conftest import advisory

from observatory.schemas import GitHubAdvisory


def test_cross_ecosystem_cases_split_packages_and_preserve_ranges():
    multi = advisory("GHSA-MULTI-0001", "CVE-2024-0001", "1.0.1")
    multi["source_code_location"] = "https://github.com/warp-tech/russh"
    multi["vulnerabilities"][0]["package"]["name"] = "paramiko"
    multi["vulnerabilities"].append(
        {
            "package": {"ecosystem": "rust", "name": "russh"},
            "vulnerable_version_range": "< 0.40.2",
            "first_patched_version": "0.40.2",
            "vulnerable_functions": [],
        }
    )
    multi["vulnerabilities"].append(
        {
            "package": {"ecosystem": "pip", "name": "paramiko"},
            "vulnerable_version_range": ">= 2.5.0, < 3.4.0",
            "first_patched_version": "3.4.0",
            "vulnerable_functions": [],
        }
    )
    same_ecosystem = advisory("GHSA-MULTI-0002", "CVE-2024-0002", "2.0.0")
    same_ecosystem["vulnerabilities"].append(
        {
            "package": {"ecosystem": "pip", "name": "other"},
            "vulnerable_version_range": "< 2.0.0",
            "first_patched_version": "2.0.0",
            "vulnerable_functions": [],
        }
    )
    cases = build_cases(
        [
            GitHubAdvisory.model_validate(multi),
            GitHubAdvisory.model_validate(same_ecosystem),
        ]
    )
    assert len(cases) == 1
    assert cases[0].package_purl == "pkg:pypi/paramiko"
    assert len(cases[0].affected) == 2
    assert len(cases[0].all_packages) == 2
    assert len(registry_entries(cases)) == 1

    documents = resolve_cases(
        cases,
        {
            "pkg:pypi/paramiko": {
                "info": {"project_urls": {"Source": "https://github.com/paramiko/paramiko"}}
            }
        },
    )
    assert documents[0]["automatic_assessment"] == "registry_disagreement"
    assert documents[0]["resolved_repository_url"] is None
    assert documents[0]["registry_repository_urls"] == ["https://github.com/paramiko/paramiko"]
    assert documents[0]["git_collection_allowed"] is False
