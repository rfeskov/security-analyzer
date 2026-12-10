from __future__ import annotations

import csv

from scripts.build_pilot_sample import build_frame, github_repository, rank_frame, write_sample
from tests.conftest import advisory

from observatory.normalization.repositories import resolve_repository
from observatory.schemas import GitHubAdvisory, GitHubVulnerability


def github_advisory(ghsa_id, package, repository, cve="CVE-2024-1234"):
    value = advisory(ghsa_id, cve, "1.0.1")
    value["source_code_location"] = repository
    value["vulnerabilities"][0]["package"]["name"] = package
    return GitHubAdvisory.model_validate(value)


def test_repository_normalization_is_explicitly_github_only():
    assert github_repository("https://github.com/owner/repo") == "https://github.com/owner/repo"
    assert github_repository("https://github.com/owner/repo.git/tree/main/pkg") == (
        "https://github.com/owner/repo"
    )
    assert github_repository("https://gitlab.com/owner/repo") is None
    assert github_repository("http://github.com/owner/repo") is None


def test_frame_deduplicates_advisories_and_excludes_unmapped_sources():
    first = github_advisory("GHSA-ONE-0001", "Demo", "https://github.com/owner/demo")
    duplicate = github_advisory("GHSA-TWO-0002", "Demo", "https://github.com/owner/demo")
    unmapped = github_advisory("GHSA-THREE-0003", "Other", "https://gitlab.com/owner/other")
    frame = build_frame([first, duplicate, unmapped])
    assert len(frame) == 1
    assert frame[0].package_purl == "pkg:pypi/demo"
    assert frame[0].advisory_count == 2


def test_hash_ranking_and_csv_are_deterministic(tmp_path):
    entries = [
        github_advisory(
            f"GHSA-X-{index:04d}", f"package-{index}", f"https://github.com/owner/repo-{index}"
        )
        for index in range(4)
    ]
    forward = rank_frame(build_frame(entries), 42)
    reverse = rank_frame(build_frame(list(reversed(entries))), 42)
    assert [entry.rank for entry in forward] == [entry.rank for entry in reverse]
    path = tmp_path / "sample.csv"
    write_sample(forward[:2], path, 42)
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 2
    assert all(row["role"] == "research_pilot" for row in rows)
    assert all("deterministic_hash_seed=42" in row["notes"] for row in rows)


def paramiko_metadata():
    return {
        "info": {
            "project_urls": {
                "Homepage": "https://www.paramiko.org",
                "Source": "https://github.com/paramiko/paramiko",
            }
        }
    }


def test_multi_package_advisory_does_not_assign_russh_to_paramiko():
    record = github_advisory(
        "GHSA-45x7-px36-x8w8",
        "paramiko",
        "https://github.com/warp-tech/russh",
        cve="CVE-2023-48795",
    )
    record.vulnerabilities.append(
        GitHubVulnerability(
            package={"ecosystem": "rust", "name": "russh"},
            vulnerable_version_range="< 0.40.2",
            first_patched_version="0.40.2",
        )
    )
    frame = build_frame([record])
    assert len(frame) == 1
    assert frame[0].package_purl == "pkg:pypi/paramiko"
    resolution = resolve_repository(
        frame[0].package_purl,
        frame[0].repository_url,
        paramiko_metadata(),
    )
    assert resolution.assessment == "registry_disagreement"
    assert resolution.repository_url is None
    assert resolution.ghsa_candidate == "https://github.com/warp-tech/russh"
    assert resolution.registry_candidates == ("https://github.com/paramiko/paramiko",)
    assert resolution.allows_git_collection is False


def test_repository_resolution_match_remains_candidate_not_human_verified():
    resolution = resolve_repository(
        "pkg:pypi/demo",
        "https://github.com/example/demo",
        {"info": {"project_urls": {"Source": "https://github.com/example/demo"}}},
    )
    assert resolution.assessment == "match"
    assert resolution.repository_url == "https://github.com/example/demo"
    assert resolution.mapping_status == "needs_validation"
    assert resolution.allows_git_collection is True


def test_conflicting_sample_preserves_ghsa_provenance_but_blocks_git(tmp_path):
    record = github_advisory("GHSA-ONE-0001", "paramiko", "https://github.com/warp-tech/russh")
    entries = rank_frame(build_frame([record]), 42)
    resolution = resolve_repository(
        "pkg:pypi/paramiko",
        "https://github.com/warp-tech/russh",
        paramiko_metadata(),
    )
    path = tmp_path / "sample.csv"
    write_sample(entries, path, 42, {"pkg:pypi/paramiko": resolution})
    with path.open(newline="", encoding="utf-8") as handle:
        row = next(csv.DictReader(handle))
    assert row["repository_url"] == "https://github.com/warp-tech/russh"
    assert row["mapping_status"] == "registry_disagreement"
    assert "ghsa_candidate=https://github.com/warp-tech/russh" in row["notes"]
    assert "https://github.com/paramiko/paramiko" in row["notes"]
