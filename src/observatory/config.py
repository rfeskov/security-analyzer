from __future__ import annotations

import csv
import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from observatory.errors import ConfigurationError


def require_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise ValueError("timestamp must include a timezone")
    return value.astimezone(UTC)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ProjectConfig(StrictModel):
    name: str
    ecosystem: Literal["PyPI"]
    repository_platform: Literal["github"]


class ObservationConfig(StrictModel):
    start: datetime
    end_exclusive: datetime

    _start_utc = field_validator("start")(require_utc)
    _end_utc = field_validator("end_exclusive")(require_utc)

    @model_validator(mode="after")
    def validate_range(self) -> ObservationConfig:
        if self.end_exclusive <= self.start:
            raise ValueError("observation end must be after start")
        return self


class SampleConfig(StrictModel):
    path: Path
    mode: str
    require_reviewed_advisory: bool = True
    selection_protocol: Path


class StorageConfig(StrictModel):
    raw_dir: Path = Path("data/raw")
    git_dir: Path = Path("data/git")
    database: Path = Path("data/observatory.sqlite")
    processed_dir: Path = Path("data/processed")
    reports_dir: Path = Path("data/reports")
    validation_dir: Path = Path("data/validation")


class CollectionConfig(StrictModel):
    sources: list[Literal["git", "ghsa", "osv", "depsdev"]]
    max_concurrency: int = Field(default=4, ge=1, le=20)
    timeout_seconds: float = Field(default=30, gt=0)
    retry_attempts: int = Field(default=5, ge=1, le=10)
    max_rate_limit_wait_seconds: float = Field(default=900, ge=1, le=3600)
    resume: bool = True
    execute_repository_code: Literal[False] = False


class MaintenanceConfig(StrictModel):
    primary_window_days: int = Field(default=365, gt=0)
    sensitivity_windows_days: list[int] = Field(default_factory=lambda: [180, 365])
    exclude_bots: bool = True
    bot_logins: list[str] = Field(default_factory=list)
    merge_commits_primary: Literal["include", "exclude"] = "include"
    merge_commits_sensitivity: list[Literal["include", "exclude"]] = Field(
        default=["include", "exclude"]
    )
    identity_map: dict[str, str] | None = None


class RemediationConfig(StrictModel):
    publication_primary: Literal["ghsa_published_at", "nvd_published_at"]
    publication_sensitivity: list[Literal["ghsa_published_at", "nvd_published_at"]]
    release_timestamp: Literal["registry_published_at"]
    fixed_release_aggregation: Literal["earliest_verified"]
    right_censor_at_observation_end: Literal[True] = True


class SecurityPracticesConfig(StrictModel):
    enabled: bool = False
    use_aggregate_score_as_ground_truth: Literal[False] = False


class DependenciesConfig(StrictModel):
    enabled: bool = False
    graph_types: list[Literal["declared", "resolved", "locked"]] = Field(
        default=["declared", "resolved", "locked"]
    )


class AnalysisConfig(StrictModel):
    primary_outcome: Literal["patch_available_at_publication"]
    secondary_outcome: Literal["post_publication_fix_delay"]
    cluster_by: Literal["project_id"]
    random_seed: int = 42
    run_robustness_checks: bool = True


class ValidationConfig(StrictModel):
    manual_labels: Path
    quality_report: Path


class SelectorsConfig(StrictModel):
    ghsa_ids: list[str] = Field(default_factory=list)


class StudyConfig(StrictModel):
    schema_version: int
    status: str
    project: ProjectConfig
    observation: ObservationConfig
    sample: SampleConfig
    storage: StorageConfig = Field(default_factory=StorageConfig)
    collection: CollectionConfig
    maintenance: MaintenanceConfig
    remediation: RemediationConfig
    security_practices: SecurityPracticesConfig = Field(default_factory=SecurityPracticesConfig)
    dependencies: DependenciesConfig = Field(default_factory=DependenciesConfig)
    analysis: AnalysisConfig
    validation: ValidationConfig
    selectors: SelectorsConfig = Field(default_factory=SelectorsConfig)


class SampleProject(StrictModel):
    project_id: str
    package_purl: str
    repository_url: str
    role: str
    mapping_method: str
    mapping_status: str
    notes: str = ""


@dataclass(frozen=True)
class LoadedConfig:
    path: Path
    root: Path
    data: StudyConfig
    sample: tuple[SampleProject, ...]
    fingerprint: str

    def resolve(self, path: Path) -> Path:
        return path if path.is_absolute() else self.root / path

    @property
    def raw_dir(self) -> Path:
        return self.resolve(self.data.storage.raw_dir)

    @property
    def git_dir(self) -> Path:
        return self.resolve(self.data.storage.git_dir)

    @property
    def database(self) -> Path:
        return self.resolve(self.data.storage.database)

    @property
    def processed_dir(self) -> Path:
        return self.resolve(self.data.storage.processed_dir)

    @property
    def reports_dir(self) -> Path:
        return self.resolve(self.data.storage.reports_dir)


def load_config(path: Path) -> LoadedConfig:
    config_path = path.resolve()
    raw_bytes = config_path.read_bytes()
    try:
        data = StudyConfig.model_validate(yaml.safe_load(raw_bytes))
    except Exception as exc:
        raise ConfigurationError(f"Invalid configuration {config_path}: {exc}") from exc
    root = config_path.parent.parent if config_path.parent.name == "configs" else config_path.parent
    sample_path = data.sample.path if data.sample.path.is_absolute() else root / data.sample.path
    sample_bytes = sample_path.read_bytes()
    try:
        with sample_path.open(newline="", encoding="utf-8") as handle:
            sample = tuple(SampleProject.model_validate(row) for row in csv.DictReader(handle))
    except Exception as exc:
        raise ConfigurationError(f"Invalid sample {sample_path}: {exc}") from exc
    if not sample:
        raise ConfigurationError(f"Sample is empty: {sample_path}")
    project_ids = [project.project_id for project in sample]
    if len(project_ids) != len(set(project_ids)):
        raise ConfigurationError("Sample project_id values must be unique")
    fingerprint = hashlib.sha256(raw_bytes + b"\0" + sample_bytes).hexdigest()
    return LoadedConfig(config_path, root, data, sample, fingerprint)


def window_start(config: LoadedConfig, publication: datetime) -> datetime:
    return publication - timedelta(days=config.data.maintenance.primary_window_days)
