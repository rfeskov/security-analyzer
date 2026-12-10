from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from observatory.collectors.http import HttpClient
from observatory.normalization.packages import normalize_purl, package_name
from observatory.normalization.repositories import (
    RepositoryResolution,
    github_repository,
    pypi_metadata_url,
    resolve_repository,
)
from observatory.schemas import GitHubAdvisory

API_URL = "https://api.github.com/advisories"


@dataclass(frozen=True)
class FrameEntry:
    package_purl: str
    repository_url: str
    advisory_ids: tuple[str, ...]
    first_published_at: str
    last_published_at: str
    rank: str = ""

    @property
    def advisory_count(self) -> int:
        return len(self.advisory_ids)


def build_frame(advisories: list[GitHubAdvisory]) -> list[FrameEntry]:
    grouped: dict[tuple[str, str], dict[str, Any]] = {}
    for advisory in advisories:
        repository = github_repository(advisory.source_code_location)
        if repository is None or advisory.published_at is None or advisory.withdrawn_at:
            continue
        for affected in advisory.vulnerabilities:
            if affected.package.ecosystem.lower() != "pip":
                continue
            purl = normalize_purl(f"pkg:pypi/{affected.package.name}")
            key = (purl, repository)
            entry = grouped.setdefault(
                key,
                {"ids": set(), "dates": []},
            )
            entry["ids"].add(advisory.ghsa_id)
            entry["dates"].append(advisory.published_at)
    frame = []
    for (purl, repository), value in grouped.items():
        dates = sorted(value["dates"])
        frame.append(
            FrameEntry(
                package_purl=purl,
                repository_url=repository,
                advisory_ids=tuple(sorted(value["ids"])),
                first_published_at=dates[0].isoformat(),
                last_published_at=dates[-1].isoformat(),
            )
        )
    return frame


def rank_frame(frame: list[FrameEntry], seed: int) -> list[FrameEntry]:
    ranked = [
        FrameEntry(
            **{
                **entry.__dict__,
                "rank": hashlib.sha256(
                    f"{seed}\0{entry.package_purl}\0{entry.repository_url}".encode()
                ).hexdigest(),
            }
        )
        for entry in frame
    ]
    return sorted(ranked, key=lambda entry: entry.rank)


def write_sample(
    entries: list[FrameEntry],
    path: Path,
    seed: int,
    resolutions: dict[str, RepositoryResolution] | None = None,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    used_ids: set[str] = set()
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "project_id",
                "package_purl",
                "repository_url",
                "role",
                "mapping_method",
                "mapping_status",
                "notes",
            ],
        )
        writer.writeheader()
        for position, entry in enumerate(entries, start=1):
            package = entry.package_purl.rsplit("/", 1)[-1]
            base_id = "pypi-" + re.sub(r"[^a-z0-9]+", "-", package.lower()).strip("-")
            project_id = base_id
            if project_id in used_ids:
                project_id = f"{base_id}-{entry.rank[:8]}"
            used_ids.add(project_id)
            resolution = resolutions.get(entry.package_purl) if resolutions else None
            notes = [
                f"deterministic_hash_seed={seed}",
                f"rank_position={position}",
                f"advisories={entry.advisory_count}",
                f"ghsa_candidate={entry.repository_url}",
            ]
            if resolution:
                notes.append(
                    "registry_candidates=" + ";".join(resolution.registry_candidates)
                    if resolution.registry_candidates
                    else "registry_candidates="
                )
            writer.writerow(
                {
                    "project_id": project_id,
                    "package_purl": entry.package_purl,
                    "repository_url": (
                        resolution.repository_url
                        if resolution and resolution.repository_url
                        else entry.repository_url
                    ),
                    "role": "research_pilot",
                    "mapping_method": (
                        resolution.mapping_method if resolution else "ghsa_source_code_location"
                    ),
                    "mapping_status": (
                        resolution.mapping_status if resolution else "needs_validation"
                    ),
                    "notes": ";".join(notes),
                }
            )


def resolution_document(resolution: RepositoryResolution) -> dict[str, Any]:
    return {
        "package_purl": resolution.package_purl,
        "ghsa_candidate_repository_url": resolution.ghsa_candidate,
        "registry_repository_urls": list(resolution.registry_candidates),
        "resolved_repository_url": resolution.repository_url,
        "automatic_assessment": resolution.assessment,
        "mapping_method": resolution.mapping_method,
        "mapping_status": resolution.mapping_status,
        "git_collection_allowed": resolution.allows_git_collection,
        "notes": resolution.notes,
    }


def write_resolution_report(
    entries: list[FrameEntry],
    path: Path,
    seed: int,
    resolutions: dict[str, RepositoryResolution],
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "seed": seed,
                "scope": (
                    "Affected packages are identified from advisory vulnerabilities; "
                    "repository resolution compares independent registry evidence. "
                    "No human verification is implied."
                ),
                "assessment_counts": dict(
                    sorted(Counter(value.assessment for value in resolutions.values()).items())
                ),
                "entries": [
                    {
                        "rank": entry.rank,
                        "advisory_count": entry.advisory_count,
                        **resolution_document(resolutions[entry.package_purl]),
                    }
                    for entry in entries
                ],
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )


def write_frame_metadata(
    entries: list[FrameEntry],
    path: Path,
    *,
    seed: int,
    start: datetime,
    end: datetime,
    raw_manifest: str | None,
    resolutions: dict[str, RepositoryResolution] | None = None,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    document = {
        "schema_version": 2 if resolutions else 1,
        "generated_at": datetime.now(UTC).isoformat(),
        "source": API_URL,
        "observation_start": start.isoformat(),
        "observation_end_exclusive": end.isoformat(),
        "selection": "sha256(seed + package_purl + repository_url), ascending",
        "seed": seed,
        "raw_manifest": raw_manifest,
        "eligible_count": len(entries),
        "entries": [
            {
                "package_purl": entry.package_purl,
                "repository_url": entry.repository_url,
                "repository_url_provenance": "ghsa_source_code_location_candidate",
                "advisory_ids": entry.advisory_ids,
                "advisory_count": entry.advisory_count,
                "first_published_at": entry.first_published_at,
                "last_published_at": entry.last_published_at,
                "rank": entry.rank,
                "repository_resolution": (
                    resolution_document(resolutions[entry.package_purl])
                    if resolutions and entry.package_purl in resolutions
                    else None
                ),
            }
            for entry in entries
        ],
    }
    path.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def resolve_frame(
    entries: list[FrameEntry],
    registry_metadata: dict[str, dict[str, Any]],
) -> dict[str, RepositoryResolution]:
    return {
        entry.package_purl: resolve_repository(
            entry.package_purl,
            entry.repository_url,
            registry_metadata.get(entry.package_purl, {}),
        )
        for entry in entries
    }


def fetch_registry_metadata(entries: list[FrameEntry], raw_dir: Path) -> dict[str, dict[str, Any]]:
    raw_dir.mkdir(parents=True, exist_ok=True)
    documents: dict[str, dict[str, Any]] = {}
    manifest_entries = []
    with HttpClient(timeout_seconds=20, retry_attempts=3) as client:
        for entry in entries:
            url = pypi_metadata_url(entry.package_purl)
            result = client.get(url, allowed_statuses=(200, 404))
            digest = hashlib.sha256(result.content).hexdigest()
            path = raw_dir / f"{package_name(entry.package_purl)}-{digest[:12]}.json"
            if not path.exists():
                path.write_bytes(result.content)
            documents[entry.package_purl] = (
                result.data if result.status_code == 200 and isinstance(result.data, dict) else {}
            )
            manifest_entries.append(
                {
                    "package_purl": entry.package_purl,
                    "url": url,
                    "http_status": result.status_code,
                    "sha256": digest,
                    "path": path.name,
                }
            )
    (raw_dir / "manifest.json").write_text(
        json.dumps({"schema_version": 1, "entries": manifest_entries}, indent=2, sort_keys=True)
        + "\n",
        encoding="utf-8",
    )
    return documents


def load_registry_metadata(
    entries: list[FrameEntry], manifest_path: Path, raw_root: Path
) -> dict[str, dict[str, Any]]:
    document = json.loads(manifest_path.read_text(encoding="utf-8"))
    saved_by_url = {entry["url"]: entry for entry in document["entries"]}
    documents = {}
    for entry in entries:
        url = pypi_metadata_url(entry.package_purl)
        saved = saved_by_url.get(url)
        if saved is None:
            raise ValueError(f"Registry manifest has no entry for {entry.package_purl}")
        if Path(saved["path"]).name != saved["path"]:
            raise ValueError(f"Unsafe registry metadata path: {saved['path']}")
        path = raw_root / saved["path"]
        content = path.read_bytes()
        digest = hashlib.sha256(content).hexdigest()
        if digest != saved["sha256"]:
            raise ValueError(f"Registry metadata hash mismatch: {path}")
        payload = json.loads(content) if saved["http_status"] == 200 else {}
        documents[entry.package_purl] = payload if isinstance(payload, dict) else {}
    return documents


def fetch_advisories(
    raw_dir: Path,
    start: datetime,
    end: datetime,
) -> tuple[list[GitHubAdvisory], str]:
    raw_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = raw_dir / "manifest.json"
    pages: list[dict[str, str]] = []
    advisories: list[GitHubAdvisory] = []
    params: dict[str, str | int] | None = {
        "ecosystem": "pip",
        "type": "reviewed",
        "published": (
            f"{start.date().isoformat()}..{(end - timedelta(days=1)).date().isoformat()}"
        ),
        "per_page": 100,
        "sort": "published",
        "direction": "asc",
    }
    url: str | None = API_URL
    with HttpClient(
        timeout_seconds=30,
        retry_attempts=5,
        github_token=os.environ.get("GITHUB_TOKEN"),
        max_rate_limit_wait_seconds=1800,
    ) as client:
        while url:
            result = client.get(url, params=params)
            digest = hashlib.sha256(result.content).hexdigest()
            page_path = raw_dir / f"page-{len(pages) + 1:04d}-{digest[:12]}.json"
            page_path.write_bytes(result.content)
            pages.append(
                {
                    "url": result.url,
                    "sha256": digest,
                    "path": page_path.name,
                    "retrieved_at": datetime.now(UTC).isoformat(),
                }
            )
            page_advisories = [GitHubAdvisory.model_validate(item) for item in result.data]
            advisories.extend(page_advisories)
            url = result.links.get("next", {}).get("url")
            params = None
    manifest = {
        "schema_version": 1,
        "pages": pages,
        "advisory_count": len(advisories),
        "raw_manifest_sha256": hashlib.sha256(
            json.dumps(pages, sort_keys=True).encode()
        ).hexdigest(),
    }
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    return advisories, str(manifest_path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build a deterministic PyPI research pilot")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--sample-size", type=int, default=15)
    parser.add_argument("--start", default="2022-01-01T00:00:00Z")
    parser.add_argument("--end-exclusive", default="2026-01-01T00:00:00Z")
    parser.add_argument("--input", type=Path)
    parser.add_argument("--sample", type=Path, default=Path("configs/pypi-pilot-projects.csv"))
    parser.add_argument(
        "--frame", type=Path, default=Path("data/processed/pilot-sampling-frame.json")
    )
    parser.add_argument("--raw-dir", type=Path, default=Path("data/raw/pilot-sampling"))
    parser.add_argument("--registry-dir", type=Path, default=Path("data/raw/pilot-registry"))
    parser.add_argument("--registry-manifest", type=Path)
    parser.add_argument("--registry-root", type=Path)
    parser.add_argument(
        "--resolutions",
        type=Path,
        default=Path("data/processed/pilot-repository-resolutions.json"),
    )
    args = parser.parse_args(argv)
    start = datetime.fromisoformat(args.start.replace("Z", "+00:00"))
    end = datetime.fromisoformat(args.end_exclusive.replace("Z", "+00:00"))
    raw_manifest = None
    if args.input:
        advisories = [
            GitHubAdvisory.model_validate(item) for item in json.loads(args.input.read_text())
        ]
    else:
        advisories, raw_manifest = fetch_advisories(args.raw_dir, start, end)
    ranked = rank_frame(build_frame(advisories), args.seed)
    selected = ranked[: args.sample_size]
    if args.registry_manifest:
        registry_metadata = load_registry_metadata(
            selected,
            args.registry_manifest,
            args.registry_root or args.registry_manifest.parent / "raw",
        )
    else:
        registry_metadata = fetch_registry_metadata(selected, args.registry_dir)
    resolutions = resolve_frame(selected, registry_metadata)
    write_sample(selected, args.sample, args.seed, resolutions)
    write_frame_metadata(
        ranked,
        args.frame,
        seed=args.seed,
        start=start,
        end=end,
        raw_manifest=raw_manifest,
        resolutions=resolutions,
    )
    write_resolution_report(selected, args.resolutions, args.seed, resolutions)
    print(f"Eligible package/repository pairs: {len(ranked)}")
    print(f"Selected pilot projects: {len(selected)}")
    for entry in selected:
        resolution = resolutions[entry.package_purl]
        print(
            f"- {entry.package_purl}: GHSA={entry.repository_url}; "
            f"resolved={resolution.repository_url}; assessment={resolution.assessment}"
        )
    print(f"Repository resolutions: {args.resolutions}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
