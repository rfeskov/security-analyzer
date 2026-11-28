from __future__ import annotations

from observatory.normalization.packages import package_name, purl_from_ecosystem
from observatory.schemas import GitHubAdvisory, OSVRecord


def aliases_for(ghsa: GitHubAdvisory, osv: OSVRecord | None) -> set[str]:
    aliases = {ghsa.ghsa_id}
    if ghsa.cve_id:
        aliases.add(ghsa.cve_id)
    for identifier in ghsa.identifiers:
        value = identifier.get("value")
        if value:
            aliases.add(value)
    if osv:
        aliases.add(osv.id)
        aliases.update(osv.aliases)
    return aliases


def canonical_vulnerability_id(ghsa: GitHubAdvisory, osv: OSVRecord | None) -> str:
    if ghsa.cve_id:
        return ghsa.cve_id
    aliases = aliases_for(ghsa, osv)
    cves = sorted(alias for alias in aliases if alias.startswith("CVE-"))
    return cves[0] if cves else ghsa.ghsa_id


def fixed_versions(
    ghsa: GitHubAdvisory,
    osv: OSVRecord | None,
    package_purl: str,
) -> set[str]:
    name = package_name(package_purl)
    versions: set[str] = set()
    for vulnerability in ghsa.vulnerabilities:
        if vulnerability.package.ecosystem.lower() not in {"pypi", "pip"}:
            continue
        if (
            not vulnerability.first_patched_version
            or not vulnerability.first_patched_version.strip()
        ):
            continue
        affected_purl = purl_from_ecosystem(
            vulnerability.package.ecosystem,
            vulnerability.package.name,
        )
        if affected_purl == package_purl:
            versions.add(vulnerability.first_patched_version.strip())
    if osv:
        for affected in osv.affected:
            if affected.package.ecosystem.lower() not in {"pypi", "pip"}:
                continue
            affected_purl = purl_from_ecosystem(affected.package.ecosystem, affected.package.name)
            if affected_purl != package_purl or package_name(affected_purl) != name:
                continue
            for version_range in affected.ranges:
                if version_range.type != "ECOSYSTEM":
                    continue
                versions.update(
                    event.fixed.strip()
                    for event in version_range.events
                    if event.fixed and event.fixed.strip()
                )
    return versions
