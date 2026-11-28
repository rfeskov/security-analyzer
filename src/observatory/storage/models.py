from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class DatasetInfo(Base):
    __tablename__ = "dataset_info"

    key: Mapped[str] = mapped_column(String, primary_key=True)
    value: Mapped[str] = mapped_column(String)


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    package_purl: Mapped[str] = mapped_column(String, index=True)
    repository_url: Mapped[str] = mapped_column(String)
    ecosystem: Mapped[str] = mapped_column(String)
    role: Mapped[str] = mapped_column(String)
    mapping_method: Mapped[str] = mapped_column(String)
    mapping_status: Mapped[str] = mapped_column(String)
    notes: Mapped[str] = mapped_column(String, default="")


class Vulnerability(Base):
    __tablename__ = "vulnerabilities"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    canonical_source_id: Mapped[str] = mapped_column(String, index=True)
    aliases: Mapped[list[str]] = mapped_column(JSON)
    ghsa_published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    nvd_published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    severity: Mapped[dict[str, Any]] = mapped_column(JSON)
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source_urls: Mapped[list[str]] = mapped_column(JSON)
    raw_sha256: Mapped[list[str]] = mapped_column(JSON)


class AffectedRange(Base):
    __tablename__ = "affected_ranges"
    __table_args__ = (
        UniqueConstraint(
            "vulnerability_id",
            "package_purl",
            "source_name",
            "range_type",
            "introduced",
            "fixed_version",
            "vulnerable_version_range",
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    vulnerability_id: Mapped[str] = mapped_column(ForeignKey("vulnerabilities.id"), index=True)
    package_purl: Mapped[str] = mapped_column(String, index=True)
    range_type: Mapped[str] = mapped_column(String)
    introduced: Mapped[str | None] = mapped_column(String)
    fixed_version: Mapped[str | None] = mapped_column(String, index=True)
    vulnerable_version_range: Mapped[str | None] = mapped_column(String)
    source_name: Mapped[str] = mapped_column(String)
    source_url: Mapped[str] = mapped_column(String)
    raw_sha256: Mapped[str] = mapped_column(String)
    validation_status: Mapped[str] = mapped_column(String, default="unvalidated")


class Release(Base):
    __tablename__ = "releases"
    __table_args__ = (UniqueConstraint("package_purl", "version"),)

    id: Mapped[str] = mapped_column(String, primary_key=True)
    package_purl: Mapped[str] = mapped_column(String, index=True)
    version: Mapped[str] = mapped_column(String, index=True)
    registry_published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source_repository_url: Mapped[str | None] = mapped_column(String)
    repository_relation_provenance: Mapped[str | None] = mapped_column(String)
    source_url: Mapped[str] = mapped_column(String)
    raw_sha256: Mapped[str] = mapped_column(String)


class FixObservation(Base):
    __tablename__ = "fix_observations"
    __table_args__ = (UniqueConstraint("project_id", "vulnerability_id", "publication_source"),)

    id: Mapped[str] = mapped_column(String, primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    vulnerability_id: Mapped[str] = mapped_column(ForeignKey("vulnerabilities.id"), index=True)
    publication_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    publication_source: Mapped[str] = mapped_column(String)
    observation_end: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    fixed_release_id: Mapped[str | None] = mapped_column(ForeignKey("releases.id"))
    fixed_release_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    signed_release_delta_seconds: Mapped[float | None] = mapped_column(Float)
    classification: Mapped[str] = mapped_column(String, index=True)
    patch_available_at_publication: Mapped[bool | None] = mapped_column(Boolean)
    event_observed: Mapped[bool | None] = mapped_column(Boolean)
    censored: Mapped[bool | None] = mapped_column(Boolean)
    censoring_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    mapping_method: Mapped[str] = mapped_column(String)
    mapping_validated: Mapped[bool | None] = mapped_column(Boolean)


class ContributorIdentity(Base):
    __tablename__ = "contributor_identities"
    __table_args__ = (UniqueConstraint("project_id", "normalized_key"),)

    id: Mapped[str] = mapped_column(String, primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    normalized_key: Mapped[str] = mapped_column(String)
    aliases: Mapped[list[dict[str, str]]] = mapped_column(JSON)
    identity_method: Mapped[str] = mapped_column(String)
    is_bot: Mapped[bool] = mapped_column(Boolean)


class Commit(Base):
    __tablename__ = "commits"
    __table_args__ = (UniqueConstraint("project_id", "sha"),)

    id: Mapped[str] = mapped_column(String, primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    sha: Mapped[str] = mapped_column(String)
    identity_id: Mapped[str] = mapped_column(ForeignKey("contributor_identities.id"), index=True)
    author_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    committer_date: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    parent_count: Mapped[int] = mapped_column(Integer)
    is_merge: Mapped[bool] = mapped_column(Boolean)
    is_bot: Mapped[bool] = mapped_column(Boolean)
    raw_sha256: Mapped[str] = mapped_column(String)


class ProjectWindow(Base):
    __tablename__ = "project_windows"
    __table_args__ = (UniqueConstraint("project_id", "vulnerability_id", "window_definition"),)

    id: Mapped[str] = mapped_column(String, primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    vulnerability_id: Mapped[str] = mapped_column(ForeignKey("vulnerabilities.id"), index=True)
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    window_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    window_definition: Mapped[str] = mapped_column(String)
    commit_count: Mapped[int] = mapped_column(Integer)
    active_contributors: Mapped[int] = mapped_column(Integer)
    hhi: Mapped[float | None] = mapped_column(Float)
    top_1_share: Mapped[float | None] = mapped_column(Float)
    top_5_share: Mapped[float | None] = mapped_column(Float)
    contributors_to_50pct: Mapped[int | None] = mapped_column(Integer)
    merge_commit_policy: Mapped[str] = mapped_column(String)
    bot_policy_version: Mapped[str] = mapped_column(String)
    identity_map_version: Mapped[str] = mapped_column(String)
    metric_version: Mapped[str] = mapped_column(String)
    raw_sha256: Mapped[str] = mapped_column(String)


class Evidence(Base):
    __tablename__ = "evidence"
    __table_args__ = (
        UniqueConstraint("entity_type", "entity_id", "raw_object_sha256", "mapping_method"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    entity_type: Mapped[str] = mapped_column(String, index=True)
    entity_id: Mapped[str] = mapped_column(String, index=True)
    source_url: Mapped[str] = mapped_column(String)
    raw_object_sha256: Mapped[str] = mapped_column(String)
    extractor_version: Mapped[str] = mapped_column(String)
    mapping_method: Mapped[str] = mapped_column(String)
    validation_status: Mapped[str] = mapped_column(String, default="unvalidated")


class Exclusion(Base):
    __tablename__ = "exclusions"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    entity_type: Mapped[str] = mapped_column(String)
    entity_id: Mapped[str] = mapped_column(String)
    reason_code: Mapped[str] = mapped_column(String, index=True)
    reason_detail: Mapped[str] = mapped_column(String)
    excluded_at_stage: Mapped[str] = mapped_column(String)
    source_raw_sha256: Mapped[str | None] = mapped_column(String)
