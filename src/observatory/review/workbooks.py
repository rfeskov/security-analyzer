from __future__ import annotations

import csv
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from observatory.errors import ConfigurationError, SnapshotError


@dataclass(frozen=True)
class WorkbookSpec:
    filename: str
    title: str
    detail_fields: tuple[str, ...]
    evidence_fields: tuple[str, ...]
    extra_edit_fields: tuple[str, ...] = ()
    review_prompt: str = ""


WORKBOOKS = {
    "repository": WorkbookSpec(
        "repository-review.csv",
        "Repository mappings",
        (
            "project_id",
            "package_purl",
            "current_repository_url",
            "registry_repository_urls",
            "automatic_assessment",
            "resolved_repository_url",
            "mapping_status",
            "resolution_notes",
        ),
        ("pypi_metadata_url", "current_repository_url", "registry_repository_urls"),
        review_prompt=(
            "Check package ownership and canonical upstream. A fork or global advisory "
            "source is not necessarily the package maintenance repository."
        ),
    ),
    "fix-mapping": WorkbookSpec(
        "fix-mapping-review.csv",
        "Fix mappings",
        (
            "project_id",
            "vulnerability_id",
            "publication_at",
            "classification",
            "fixed_version",
            "fixed_release_at",
            "signed_delta_seconds",
            "affected_ranges",
            "fixed_versions",
            "mapping_method",
        ),
        ("evidence_urls",),
        review_prompt=(
            "Check package and affected ranges, every fixed version, earliest verified "
            "registry release timestamp, signed delta and classification."
        ),
    ),
    "fix-omission": WorkbookSpec(
        "fix-omission-review.csv",
        "Upstream fix omissions",
        (
            "project_id",
            "vulnerability_id",
            "observation_end",
            "repository_url",
            "collected_fixed_versions",
        ),
        ("candidate_upstream_urls",),
        ("upstream_fixed_versions", "upstream_search_scope"),
        review_prompt=(
            "Establish the complete upstream fixed-version set through observation_end. "
            "Compare it with collected versions; missing evidence is not proof of no fix."
        ),
    ),
    "cross-ecosystem": WorkbookSpec(
        "cross-ecosystem-review.csv",
        "Cross-ecosystem repository mappings",
        (
            "advisory_id",
            "cve_id",
            "package_purl",
            "affected_packages",
            "affected_ranges",
            "ghsa_candidate_repository_url",
            "registry_repository_urls",
            "automatic_assessment",
            "resolution_notes",
        ),
        ("candidate_upstream_urls", "ghsa_url", "pypi_metadata_url"),
        ("confirmed_repository_url",),
        review_prompt=(
            "Decide whether the GHSA candidate is valid for this package. Compare it "
            "with package-specific registry and upstream evidence; conflict alone "
            "does not prove either side."
        ),
    ),
}


def workbook_path(name: str, directory: Path) -> tuple[WorkbookSpec, Path]:
    try:
        spec = WORKBOOKS[name]
    except KeyError as exc:
        choices = ", ".join(sorted(WORKBOOKS))
        raise ConfigurationError(f"Unknown review workbook {name!r}; choose {choices}") from exc
    path = directory / spec.filename
    if not path.is_file():
        raise SnapshotError(f"Review workbook does not exist: {path}")
    return spec, path


def read_workbook(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        fields = list(reader.fieldnames or [])
        rows = list(reader)
    if not fields or "review_id" not in fields:
        raise SnapshotError(f"Review workbook has no review_id header: {path}")
    review_ids = [row["review_id"] for row in rows]
    if len(review_ids) != len(set(review_ids)):
        raise SnapshotError(f"Review workbook contains duplicate review_id values: {path}")
    if not rows:
        raise SnapshotError(f"Review workbook is empty: {path}")
    return fields, rows


def write_workbook_atomic(path: Path, fields: list[str], rows: list[dict[str, str]]) -> None:
    descriptor, temporary_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(descriptor, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_name, path)
    except BaseException:
        try:
            os.unlink(temporary_name)
        except FileNotFoundError:
            pass
        raise


def is_pending(row: dict[str, str]) -> bool:
    return row.get("label", "") in {"", "uncertain"} or row.get("reviewer_type", "") != "human"


def row_title(row: dict[str, str]) -> str:
    subject = row.get("vulnerability_id") or row.get("advisory_id") or row["review_id"]
    project = row.get("project_id") or row.get("package_purl") or ""
    return f"{project} · {subject}" if project else subject


def _evidence_rank(url: str) -> int:
    parts = urlsplit(url)
    host = (parts.hostname or "").casefold()
    path = parts.path.casefold()
    score = 100
    if host.startswith("api."):
        score += 100
    if host == "pypi.org":
        score += 50
    if host in {"nvd.nist.gov", "osv.dev", "cve.org", "www.cve.org"}:
        score += 80
    if any(
        marker in path
        for marker in (
            "/releases/",
            "/tags/",
            "/commit/",
            "/pull/",
            "/issues/",
            "changelog",
            "changes.rst",
            "release-notes",
        )
    ):
        score -= 40
    if "/security/advisories/" in path:
        score -= 35
    if host == "github.com" and path.startswith("/advisories/"):
        score -= 30
    return score


def evidence_candidates(row: dict[str, str], spec: WorkbookSpec) -> list[str]:
    urls = set()
    for field in spec.evidence_fields:
        for value in row.get(field, "").split(";"):
            url = value.strip()
            parts = urlsplit(url)
            if parts.scheme not in {"http", "https"} or not parts.hostname:
                continue
            urls.add(url)
            if parts.hostname == "api.osv.dev":
                advisory_id = parts.path.rstrip("/").rsplit("/", 1)[-1]
                if advisory_id.startswith("GHSA-"):
                    urls.add(f"https://github.com/advisories/{advisory_id}")
    return sorted(urls, key=lambda url: (_evidence_rank(url), url))


def best_evidence_url(row: dict[str, str], spec: WorkbookSpec) -> str | None:
    candidates = evidence_candidates(row, spec)
    return candidates[0] if candidates else None
