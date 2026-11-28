from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ApiModel(BaseModel):
    model_config = ConfigDict(extra="allow")


class GitHubPackage(ApiModel):
    ecosystem: str
    name: str


class GitHubVulnerability(ApiModel):
    package: GitHubPackage
    vulnerable_version_range: str | None = None
    first_patched_version: str | None = None
    vulnerable_functions: list[str] = Field(default_factory=list)


class GitHubAdvisory(ApiModel):
    ghsa_id: str
    cve_id: str | None = None
    url: str
    html_url: str
    summary: str | None = None
    type: str = "reviewed"
    severity: str | None = None
    source_code_location: str | None = None
    identifiers: list[dict[str, str]] = Field(default_factory=list)
    references: list[str] = Field(default_factory=list)
    published_at: datetime | None = None
    updated_at: datetime | None = None
    github_reviewed_at: datetime | None = None
    nvd_published_at: datetime | None = None
    withdrawn_at: datetime | None = None
    vulnerabilities: list[GitHubVulnerability] = Field(default_factory=list)
    cvss: dict[str, Any] | None = None
    cvss_severities: dict[str, Any] | None = None


class OSVPackage(ApiModel):
    name: str
    ecosystem: str
    purl: str | None = None


class OSVEvent(ApiModel):
    introduced: str | None = None
    fixed: str | None = None
    last_affected: str | None = None
    limit: str | None = None


class OSVRange(ApiModel):
    type: str
    repo: str | None = None
    events: list[OSVEvent] = Field(default_factory=list)


class OSVAffected(ApiModel):
    package: OSVPackage
    ranges: list[OSVRange] = Field(default_factory=list)
    versions: list[str] = Field(default_factory=list)
    database_specific: dict[str, Any] | None = None


class OSVRecord(ApiModel):
    id: str
    aliases: list[str] = Field(default_factory=list)
    summary: str | None = None
    modified: datetime | None = None
    published: datetime | None = None
    withdrawn: datetime | None = None
    references: list[dict[str, str]] = Field(default_factory=list)
    affected: list[OSVAffected] = Field(default_factory=list)
    severity: list[dict[str, str]] = Field(default_factory=list)
    database_specific: dict[str, Any] | None = None


class DepsDevVersionKey(ApiModel):
    system: str
    name: str
    version: str


class DepsDevGraphNode(ApiModel):
    versionKey: DepsDevVersionKey
    bundled: bool = False
    relation: str
    errors: list[str] = Field(default_factory=list)


class DepsDevGraphEdge(ApiModel):
    fromNode: int = Field(ge=0)
    toNode: int = Field(ge=0)
    requirement: str = ""


class DepsDevDependencyGraph(ApiModel):
    nodes: list[DepsDevGraphNode] = Field(default_factory=list)
    edges: list[DepsDevGraphEdge] = Field(default_factory=list)
    error: str = ""


class DepsDevRelatedProject(ApiModel):
    projectKey: dict[str, str]
    relationProvenance: str | None = None
    relationType: str | None = None


class DepsDevVersion(ApiModel):
    versionKey: DepsDevVersionKey
    publishedAt: datetime | None = None
    advisoryKeys: list[dict[str, str]] = Field(default_factory=list)
    links: list[dict[str, str]] = Field(default_factory=list)
    relatedProjects: list[DepsDevRelatedProject] = Field(default_factory=list)


class CommitRecord(ApiModel):
    sha: str
    author_name: str
    author_email: str
    author_date: datetime
    committer_date: datetime
    parents: list[str] = Field(default_factory=list)

    @property
    def is_merge(self) -> bool:
        return len(self.parents) > 1


class GitHistory(ApiModel):
    repository_url: str
    head_commit: str
    commits: list[CommitRecord]


class RawGitHubPage(ApiModel):
    advisories: list[GitHubAdvisory]


Classification = Literal[
    "fix_before_publication",
    "fix_at_publication",
    "fix_after_publication",
    "fixed_release_time_unknown",
    "no_fixed_release_observed",
    "publication_time_unknown",
]
