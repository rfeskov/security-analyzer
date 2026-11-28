from __future__ import annotations

from packageurl import PackageURL
from packaging.utils import canonicalize_name

from observatory.errors import ConfigurationError


def package_name(purl: str) -> str:
    parsed = PackageURL.from_string(purl)
    if parsed.type.lower() != "pypi" or not parsed.name:
        raise ConfigurationError(f"Expected a PyPI package URL, got: {purl}")
    return canonicalize_name(parsed.name)


def normalize_purl(purl: str, version: str | None = None) -> str:
    name = package_name(purl)
    return PackageURL(type="pypi", name=name, version=version).to_string()


def normalize_versioned_purl(purl: str) -> str:
    try:
        parsed = PackageURL.from_string(purl)
    except ValueError as exc:
        raise ConfigurationError(f"Invalid package URL: {purl}") from exc
    package_name(purl)
    if parsed.namespace or parsed.qualifiers or parsed.subpath:
        raise ConfigurationError(
            "PyPI package URL must not include namespace, qualifiers or subpath"
        )
    if not parsed.version:
        raise ConfigurationError("Dependency graph requires an exact package version")
    return normalize_purl(purl, parsed.version)


def purl_from_ecosystem(ecosystem: str, name: str) -> str:
    if ecosystem.lower() not in {"pypi", "pip"}:
        raise ConfigurationError(f"Unsupported ecosystem for MVP: {ecosystem}")
    return normalize_purl(f"pkg:pypi/{name}")
