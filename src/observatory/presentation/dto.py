from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ViewModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class HealthView(ViewModel):
    status: str
    service: str
    version: str


class ArtifactFileView(ViewModel):
    path: str
    sha256: str
    rows: int


class SnapshotSummary(ViewModel):
    run_id: str
    dataset_version: str
    created_at: datetime
    source_code_version: str
    source_code_commit: str | None
    research_config_sha256: str
    raw_object_count: int
    observation_count: int
    project_window_count: int
    is_latest: bool


class DatasetManifestView(ViewModel):
    dataset_version: str
    collection_run_id: str
    created_at: datetime
    source_code_version: str
    source_code_commit: str | None
    research_config_sha256: str
    raw_snapshot_manifest_sha256: str
    raw_object_count: int
    database_schema_version: int
    analysis_version: str
    random_seed: int
    observation_count: int
    project_window_count: int
    files: dict[str, ArtifactFileView]


class RepositoryMappingView(ViewModel):
    method: str
    status: str


class CoverageView(ViewModel):
    vulnerabilities: int
    with_fixed_release_timestamp: int
    with_maintenance_window: int
    right_censored: int
    patch_available_at_publication: int


class PublicationView(ViewModel):
    source: str
    at: datetime | None
    ghsa_published_at: datetime | None
    nvd_published_at: datetime | None


class RemediationView(ViewModel):
    classification: str
    fixed_version: str | None
    fixed_release_at: datetime | None
    signed_release_delta_seconds: float | None
    patch_available_at_publication: bool | None
    event_observed: bool | None
    censored: bool | None
    censoring_date: datetime | None
    mapping_method: str
    mapping_validated: bool | None
    display_status: str
    display_delta: str


class MaintenanceWindowView(ViewModel):
    window_start: datetime
    window_end: datetime
    window_definition: str
    commit_count: int
    active_contributors: int
    hhi: float | None
    top_1_share: float | None
    top_5_share: float | None
    contributors_to_50pct: int | None
    merge_commit_policy: str
    bot_policy_version: str
    identity_map_version: str
    metric_version: str
    raw_object_sha256: str
    metric_notice: str


class AffectedRangeView(ViewModel):
    package_purl: str
    range_type: str
    introduced: str | None
    fixed_version: str | None
    vulnerable_version_range: str | None
    source: str
    source_url: str
    raw_object_sha256: str
    validation_status: str


class EvidenceView(ViewModel):
    source_url: str
    raw_object_sha256: str
    raw_storage_path: str | None
    mapping_method: str
    extractor_version: str
    validation_status: str


class VulnerabilitySummary(ViewModel):
    project_id: str
    vulnerability_id: str
    aliases: list[str]
    publication: PublicationView
    fix_observation: RemediationView


class VulnerabilityDetails(VulnerabilitySummary):
    severity: dict
    affected_ranges: list[AffectedRangeView]
    maintenance_window: MaintenanceWindowView | None
    evidence: list[EvidenceView]


class ProjectSummary(ViewModel):
    project_id: str
    package_purl: str
    repository_url: str
    repository_mapping: RepositoryMappingView
    coverage: CoverageView
    latest_hhi: float | None
    latest_top_1_share: float | None


class ProjectDetails(ProjectSummary):
    vulnerabilities: list[VulnerabilityDetails]


class ValidationNotice(ViewModel):
    code: str
    entity: str
    detail: str


class ValidationView(ViewModel):
    schema_version: int
    status: str
    error_count: int
    warning_count: int
    errors: list[ValidationNotice]
    warnings: list[ValidationNotice]


class ExclusionView(ViewModel):
    entity_type: str
    entity_id: str
    reason_code: str
    reason_detail: str
    source_raw_sha256: str | None


class OverviewView(ViewModel):
    projects: int
    vulnerabilities: int
    coverage: CoverageView
    classifications: dict[str, int]
    unvalidated_repositories: int


class Page[T](ViewModel):
    items: list[T]
    total: int
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)
