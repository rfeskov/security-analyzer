from __future__ import annotations

from dataclasses import dataclass
from typing import Literal
from urllib.parse import quote, urlsplit

from observatory.normalization.packages import package_name

RepositoryAssessment = Literal["match", "registry_disagreement", "unknown", "ambiguous"]


@dataclass(frozen=True)
class RepositoryResolution:
    package_purl: str
    ghsa_candidate: str | None
    registry_candidates: tuple[str, ...]
    repository_url: str | None
    assessment: RepositoryAssessment
    mapping_method: str
    mapping_status: str
    notes: str

    @property
    def allows_git_collection(self) -> bool:
        return self.repository_url is not None and not requires_repository_adjudication(
            self.mapping_status
        )


def github_repository(url: str | None) -> str | None:
    if not url:
        return None
    parts = urlsplit(url)
    if (
        parts.scheme != "https"
        or parts.hostname != "github.com"
        or parts.username
        or parts.password
    ):
        return None
    segments = [segment for segment in parts.path.split("/") if segment]
    if len(segments) < 2:
        return None
    owner, repository = segments[:2]
    repository = repository.removesuffix(".git")
    if not owner or not repository:
        return None
    return f"https://github.com/{owner}/{repository}"


def pypi_metadata_url(package_purl: str) -> str:
    name = package_name(package_purl)
    return f"https://pypi.org/pypi/{quote(name, safe='')}/json"


def registry_repositories(metadata: dict) -> list[str]:
    info = metadata.get("info") or {}
    candidates = [info.get("home_page"), info.get("download_url")]
    for label, value in (info.get("project_urls") or {}).items():
        if label.casefold() not in {"sponsor", "sponsors", "donate", "donation", "funding"}:
            candidates.append(value)
    return sorted({repository for value in candidates if (repository := github_repository(value))})


def requires_repository_adjudication(mapping_status: str) -> bool:
    return mapping_status in {
        "registry_disagreement",
        "ambiguous_repository_mapping",
        "manual_validation_failed",
    }


def resolve_repository(
    package_purl: str,
    ghsa_repository_url: str | None,
    registry_metadata: dict,
) -> RepositoryResolution:
    ghsa_candidate = github_repository(ghsa_repository_url)
    registry_candidates = tuple(registry_repositories(registry_metadata))
    if ghsa_candidate and ghsa_candidate in registry_candidates:
        return RepositoryResolution(
            package_purl,
            ghsa_candidate,
            registry_candidates,
            ghsa_candidate,
            "match",
            "ghsa_source_code_location+pypi_registry",
            "needs_validation",
            (
                "GHSA and registry identify the same repository; "
                "independent validation remains required."
            ),
        )
    if not registry_candidates:
        return RepositoryResolution(
            package_purl,
            ghsa_candidate,
            (),
            ghsa_candidate,
            "unknown",
            "ghsa_source_code_location" if ghsa_candidate else "unresolved",
            "needs_validation",
            "Registry has no GitHub repository candidate; the GHSA candidate remains unverified.",
        )
    if ghsa_candidate is None:
        if len(registry_candidates) == 1:
            return RepositoryResolution(
                package_purl,
                None,
                registry_candidates,
                registry_candidates[0],
                "unknown",
                "pypi_registry",
                "needs_validation",
                "GHSA has no valid candidate; the unique registry candidate requires validation.",
            )
        return RepositoryResolution(
            package_purl,
            None,
            registry_candidates,
            None,
            "ambiguous",
            "repository_resolution_required",
            "ambiguous_repository_mapping",
            "GHSA has no valid candidate and registry metadata contains multiple repositories.",
        )
    return RepositoryResolution(
        package_purl,
        ghsa_candidate,
        registry_candidates,
        None,
        "registry_disagreement",
        "ghsa_source_code_location+pypi_registry_conflict",
        "registry_disagreement",
        (
            f"GHSA candidate {ghsa_candidate} disagrees with registry candidates "
            f"{';'.join(registry_candidates)}; no repository is selected for Git collection."
        ),
    )
