from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from observatory.normalization.packages import normalize_purl
from observatory.normalization.repositories import resolve_repository
from observatory.schemas import GitHubAdvisory, GitHubVulnerability
from scripts.build_pilot_sample import (
    FrameEntry,
    fetch_registry_metadata,
    load_registry_metadata,
    resolution_document,
)


@dataclass(frozen=True)
class AdvisoryPackageCase:
    advisory: GitHubAdvisory
    package_purl: str
    affected: tuple[GitHubVulnerability, ...]
    all_packages: tuple[tuple[str, str], ...]


def load_advisories(raw_dir: Path) -> list[GitHubAdvisory]:
    advisories: list[GitHubAdvisory] = []
    for path in sorted(raw_dir.glob("page-*.json")):
        advisories.extend(
            GitHubAdvisory.model_validate(item) for item in json.loads(path.read_text())
        )
    return advisories


def package_keys(advisory: GitHubAdvisory) -> set[tuple[str, str]]:
    return {
        (affected.package.ecosystem.casefold(), affected.package.name.casefold())
        for affected in advisory.vulnerabilities
    }


def build_cases(advisories: list[GitHubAdvisory]) -> list[AdvisoryPackageCase]:
    cases = []
    for advisory in advisories:
        packages = package_keys(advisory)
        if len({ecosystem for ecosystem, _ in packages}) <= 1:
            continue
        affected_by_purl: dict[str, list[GitHubVulnerability]] = defaultdict(list)
        for affected in advisory.vulnerabilities:
            if affected.package.ecosystem.casefold() in {"pip", "pypi"}:
                purl = normalize_purl(f"pkg:pypi/{affected.package.name}")
                affected_by_purl[purl].append(affected)
        all_packages = tuple(sorted(packages))
        for purl, affected_values in affected_by_purl.items():
            cases.append(AdvisoryPackageCase(advisory, purl, tuple(affected_values), all_packages))
    return sorted(cases, key=lambda case: (case.advisory.ghsa_id, case.package_purl))


def registry_entries(cases: list[AdvisoryPackageCase]) -> list[FrameEntry]:
    first_by_purl = {case.package_purl: case for case in cases}
    entries = []
    for purl, case in sorted(first_by_purl.items()):
        published = case.advisory.published_at.isoformat() if case.advisory.published_at else ""
        entries.append(
            FrameEntry(
                package_purl=purl,
                repository_url=case.advisory.source_code_location or "",
                advisory_ids=(case.advisory.ghsa_id,),
                first_published_at=published,
                last_published_at=published,
            )
        )
    return entries


def resolve_cases(
    cases: list[AdvisoryPackageCase], registry_metadata: dict[str, dict[str, Any]]
) -> list[dict[str, Any]]:
    documents = []
    for case in cases:
        resolution = resolve_repository(
            case.package_purl,
            case.advisory.source_code_location,
            registry_metadata.get(case.package_purl, {}),
        )
        documents.append(
            {
                "advisory_id": case.advisory.ghsa_id,
                "cve_id": case.advisory.cve_id,
                "summary": case.advisory.summary,
                "withdrawn_at": (
                    case.advisory.withdrawn_at.isoformat() if case.advisory.withdrawn_at else None
                ),
                "research_eligible": case.advisory.withdrawn_at is None,
                "affected_packages": [
                    {"ecosystem": ecosystem, "name": name} for ecosystem, name in case.all_packages
                ],
                "affected_ranges": [
                    {
                        "package_purl": case.package_purl,
                        "vulnerable_version_range": affected.vulnerable_version_range,
                        "fixed_version": affected.first_patched_version,
                    }
                    for affected in case.affected
                ],
                **resolution_document(resolution),
            }
        )
    return documents


def write_report(
    output: Path,
    raw_dir: Path,
    advisories: list[GitHubAdvisory],
    cases: list[AdvisoryPackageCase],
    documents: list[dict[str, Any]],
) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    eligible = [document for document in documents if document["research_eligible"]]
    raw_manifest = raw_dir / "manifest.json"
    report = {
        "schema_version": 1,
        "scope": (
            "Cross-ecosystem advisories contain more than one affected ecosystem. "
            "Each affected PyPI package is resolved independently; "
            "no human verification is implied."
        ),
        "source": "Saved GHSA pilot-sampling pages and PyPI registry metadata",
        "raw_manifest": str(raw_manifest) if raw_manifest.exists() else None,
        "raw_manifest_sha256": (
            hashlib.sha256(raw_manifest.read_bytes()).hexdigest() if raw_manifest.exists() else None
        ),
        "advisories_total": len(advisories),
        "multi_package_advisories": sum(len(package_keys(advisory)) > 1 for advisory in advisories),
        "cross_ecosystem_advisories": len({case.advisory.ghsa_id for case in cases}),
        "withdrawn_cross_ecosystem_advisories": len(
            {case.advisory.ghsa_id for case in cases if case.advisory.withdrawn_at is not None}
        ),
        "unique_pypi_packages": len({case.package_purl for case in cases}),
        "advisory_package_pairs": len(cases),
        "assessment_counts": dict(
            sorted(Counter(document["automatic_assessment"] for document in eligible).items())
        ),
        "entries": documents,
    }
    output.write_text(json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False) + "\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Resolve repositories for every PyPI package in cross-ecosystem advisories"
    )
    parser.add_argument("--raw-dir", type=Path, default=Path("data/raw/pilot-sampling"))
    parser.add_argument("--registry-dir", type=Path, default=Path("data/raw/pilot-registry"))
    parser.add_argument("--registry-manifest", type=Path)
    parser.add_argument("--registry-root", type=Path)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("data/reports/cross-ecosystem-repository-resolutions.json"),
    )
    args = parser.parse_args(argv)
    advisories = load_advisories(args.raw_dir)
    cases = build_cases(advisories)
    entries = registry_entries(cases)
    if args.registry_manifest:
        metadata = load_registry_metadata(
            entries,
            args.registry_manifest,
            args.registry_root or args.registry_manifest.parent / "raw",
        )
    else:
        metadata = fetch_registry_metadata(entries, args.registry_dir)
    documents = resolve_cases(cases, metadata)
    write_report(args.output, args.raw_dir, advisories, cases, documents)
    eligible = [document for document in documents if document["research_eligible"]]
    counts = Counter(document["automatic_assessment"] for document in eligible)
    print(f"Advisories: {len(advisories)}")
    print(f"Cross-ecosystem advisories: {len({case.advisory.ghsa_id for case in cases})}")
    print(f"PyPI advisory/package pairs: {len(cases)}")
    print(f"Unique PyPI packages: {len(entries)}")
    print(f"Assessments: {dict(sorted(counts.items()))}")
    for document in eligible:
        if document["automatic_assessment"] == "registry_disagreement":
            print(
                f"- {document['advisory_id']} / {document['package_purl']}: "
                f"GHSA={document['ghsa_candidate_repository_url']}; "
                f"registry={document['registry_repository_urls']}"
            )
    print(f"Report: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
