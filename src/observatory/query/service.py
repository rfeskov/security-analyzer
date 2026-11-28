from __future__ import annotations

import csv
import io
import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from observatory.config import LoadedConfig
from observatory.errors import SnapshotError
from observatory.ids import utc
from observatory.presentation.dto import (
    AffectedRangeView,
    CoverageView,
    DatasetManifestView,
    EvidenceView,
    ExclusionView,
    MaintenanceWindowView,
    OverviewView,
    Page,
    ProjectDetails,
    ProjectSummary,
    PublicationView,
    RemediationView,
    RepositoryMappingView,
    SnapshotSummary,
    ValidationView,
    VulnerabilityDetails,
    VulnerabilitySummary,
)
from observatory.presentation.formatters import remediation_display
from observatory.query.errors import ReportLookupError, not_found
from observatory.storage.database import session_scope
from observatory.storage.models import (
    AffectedRange,
    DatasetInfo,
    Evidence,
    Exclusion,
    FixObservation,
    Project,
    ProjectWindow,
    Release,
    Vulnerability,
)
from observatory.storage.raw import latest_snapshot
from observatory.validation import collect_validation

_LEGACY_FIX_KEYS = (
    "classification",
    "fixed_version",
    "fixed_release_at",
    "signed_release_delta_seconds",
    "patch_available_at_publication",
    "event_observed",
    "censored",
    "censoring_date",
    "mapping_method",
    "mapping_validated",
)
_LEGACY_WINDOW_KEYS = (
    "window_start",
    "window_end",
    "window_definition",
    "commit_count",
    "active_contributors",
    "hhi",
    "top_1_share",
    "top_5_share",
    "contributors_to_50pct",
    "merge_commit_policy",
    "bot_policy_version",
    "identity_map_version",
    "metric_version",
    "raw_object_sha256",
)


class ReportQueryService:
    def __init__(self, config: LoadedConfig) -> None:
        self.config = config

    def list_snapshots(self) -> list[SnapshotSummary]:
        manifest = self._manifest()
        return [
            SnapshotSummary(
                run_id=manifest.collection_run_id,
                dataset_version=manifest.dataset_version,
                created_at=manifest.created_at,
                source_code_version=manifest.source_code_version,
                source_code_commit=manifest.source_code_commit,
                research_config_sha256=manifest.research_config_sha256,
                raw_object_count=manifest.raw_object_count,
                observation_count=manifest.observation_count,
                project_window_count=manifest.project_window_count,
                is_latest=True,
            )
        ]

    def get_snapshot(self, run_id: str) -> SnapshotSummary:
        snapshot = self.list_snapshots()[0]
        if run_id not in {"latest", snapshot.run_id}:
            raise not_found("Snapshot", run_id)
        return snapshot

    def get_manifest(self, run_id: str) -> DatasetManifestView:
        self.get_snapshot(run_id)
        return self._manifest()

    def get_artifact_path(self, run_id: str, artifact_name: str) -> Path:
        manifest = self.get_manifest(run_id)
        artifact = manifest.files.get(artifact_name)
        if artifact is None:
            raise not_found("Artifact", artifact_name)
        processed_root = self.config.processed_dir.resolve()
        path = (self.config.root / artifact.path).resolve()
        if not path.is_relative_to(processed_root) or not path.is_file():
            raise not_found("Artifact", artifact_name)
        return path

    def get_overview(self, run_id: str) -> OverviewView:
        self.get_snapshot(run_id)
        with session_scope(self.config.database, read_only=True) as session:
            observations = session.query(FixObservation).all()
            classification_rows = (
                session.query(FixObservation.classification, func.count())
                .group_by(FixObservation.classification)
                .all()
            )
            classifications: dict[str, int] = {name: count for name, count in classification_rows}
            return OverviewView(
                projects=session.query(Project).count(),
                vulnerabilities=len(observations),
                coverage=CoverageView(
                    vulnerabilities=len(observations),
                    with_fixed_release_timestamp=sum(
                        row.fixed_release_at is not None for row in observations
                    ),
                    with_maintenance_window=session.query(ProjectWindow).count(),
                    right_censored=sum(row.censored is True for row in observations),
                    patch_available_at_publication=sum(
                        row.patch_available_at_publication is True for row in observations
                    ),
                ),
                classifications=classifications,
                unvalidated_repositories=session.query(Project)
                .filter(Project.mapping_status != "validated")
                .count(),
            )

    def list_projects(
        self,
        run_id: str,
        *,
        offset: int = 0,
        limit: int = 50,
        search: str | None = None,
        classification: str | None = None,
        mapping_status: str | None = None,
    ) -> Page[ProjectSummary]:
        self.get_snapshot(run_id)
        with session_scope(self.config.database, read_only=True) as session:
            query = session.query(Project)
            if search:
                pattern = f"%{search}%"
                query = query.filter(
                    or_(
                        Project.package_purl.contains(pattern),
                        Project.repository_url.contains(pattern),
                        Project.id.contains(pattern),
                    )
                )
            if mapping_status:
                query = query.filter(Project.mapping_status == mapping_status)
            if classification:
                query = (
                    query.join(FixObservation, FixObservation.project_id == Project.id)
                    .filter(FixObservation.classification == classification)
                    .distinct()
                )
            total = query.count()
            projects = query.order_by(Project.id).offset(offset).limit(limit).all()
            project_ids = [project.id for project in projects]
            observations = (
                session.query(FixObservation)
                .filter(FixObservation.project_id.in_(project_ids))
                .all()
                if project_ids
                else []
            )
            windows = (
                session.query(ProjectWindow).filter(ProjectWindow.project_id.in_(project_ids)).all()
                if project_ids
                else []
            )
            observation_groups = _group_by(observations, lambda row: row.project_id)
            window_groups = _group_by(windows, lambda row: row.project_id)
            items = [
                self._project_summary(
                    project,
                    observation_groups.get(project.id, []),
                    window_groups.get(project.id, []),
                )
                for project in projects
            ]
        return Page(items=items, total=total, limit=limit, offset=offset)

    def get_project(self, run_id: str, project_id: str) -> ProjectDetails:
        self.get_snapshot(run_id)
        with session_scope(self.config.database, read_only=True) as session:
            project = session.get(Project, project_id)
            if project is None:
                raise not_found("Project", project_id)
            observations = (
                session.query(FixObservation)
                .filter(FixObservation.project_id == project_id)
                .order_by(FixObservation.vulnerability_id)
                .all()
            )
            windows = (
                session.query(ProjectWindow).filter(ProjectWindow.project_id == project_id).all()
            )
            summary = self._project_summary(project, observations, windows)
            vulnerabilities = [
                self._vulnerability_details(session, project.id, observation)
                for observation in observations
            ]
        return ProjectDetails(
            **summary.model_dump(),
            vulnerabilities=vulnerabilities,
        )

    def list_vulnerabilities(
        self,
        run_id: str,
        project_id: str,
        *,
        offset: int = 0,
        limit: int = 50,
        classification: str | None = None,
    ) -> Page[VulnerabilitySummary]:
        self.get_snapshot(run_id)
        with session_scope(self.config.database, read_only=True) as session:
            if session.get(Project, project_id) is None:
                raise not_found("Project", project_id)
            query = session.query(FixObservation).filter(FixObservation.project_id == project_id)
            if classification:
                query = query.filter(FixObservation.classification == classification)
            total = query.count()
            observations = (
                query.order_by(FixObservation.vulnerability_id).offset(offset).limit(limit).all()
            )
            items = [
                self._vulnerability_summary(session, project_id, observation)
                for observation in observations
            ]
        return Page(items=items, total=total, limit=limit, offset=offset)

    def get_vulnerability(
        self,
        run_id: str,
        vulnerability_id: str,
        *,
        project_id: str | None = None,
    ) -> VulnerabilityDetails:
        self.get_snapshot(run_id)
        with session_scope(self.config.database, read_only=True) as session:
            query = session.query(FixObservation).filter(
                FixObservation.vulnerability_id == vulnerability_id
            )
            if project_id:
                query = query.filter(FixObservation.project_id == project_id)
            observations = query.order_by(FixObservation.project_id).all()
            if not observations:
                raise not_found("Vulnerability", vulnerability_id)
            project_ids = {observation.project_id for observation in observations}
            if project_id is None and len(project_ids) > 1:
                raise ReportLookupError(
                    409,
                    "ambiguous_vulnerability",
                    "Vulnerability belongs to multiple projects; specify project_id",
                )
            selected = observations[0] if project_id is None else observations[-1]
            return self._vulnerability_details(session, selected.project_id, selected)

    def list_exclusions(
        self,
        run_id: str,
        *,
        offset: int = 0,
        limit: int = 100,
    ) -> Page[ExclusionView]:
        self.get_snapshot(run_id)
        with session_scope(self.config.database, read_only=True) as session:
            query = session.query(Exclusion)
            total = query.count()
            rows = query.order_by(Exclusion.id).offset(offset).limit(limit).all()
            items = [
                ExclusionView(
                    entity_type=row.entity_type,
                    entity_id=row.entity_id,
                    reason_code=row.reason_code,
                    reason_detail=row.reason_detail,
                    source_raw_sha256=row.source_raw_sha256,
                )
                for row in rows
            ]
        return Page(items=items, total=total, limit=limit, offset=offset)

    def get_validation(self, run_id: str) -> ValidationView:
        self.get_snapshot(run_id)
        return ValidationView.model_validate(collect_validation(self.config))

    def export_observations_csv(self, run_id: str) -> str:
        self.get_snapshot(run_id)
        output = io.StringIO()
        writer = csv.writer(output, lineterminator="\n")
        writer.writerow(
            [
                "project_id",
                "vulnerability_id",
                "publication_source",
                "publication_at",
                "fixed_version",
                "fixed_release_at",
                "signed_release_delta_seconds",
                "classification",
                "patch_available_at_publication",
                "event_observed",
                "censored",
                "censoring_date",
                "hhi",
                "top_1_share",
            ]
        )
        with session_scope(self.config.database, read_only=True) as session:
            observations = (
                session.query(FixObservation)
                .order_by(FixObservation.project_id, FixObservation.vulnerability_id)
                .all()
            )
            for observation in observations:
                release = (
                    session.get(Release, observation.fixed_release_id)
                    if observation.fixed_release_id
                    else None
                )
                window = (
                    session.query(ProjectWindow)
                    .filter(
                        ProjectWindow.project_id == observation.project_id,
                        ProjectWindow.vulnerability_id == observation.vulnerability_id,
                    )
                    .one_or_none()
                )
                writer.writerow(
                    [
                        observation.project_id,
                        observation.vulnerability_id,
                        observation.publication_source,
                        _iso(observation.publication_at),
                        release.version if release else None,
                        _iso(observation.fixed_release_at),
                        observation.signed_release_delta_seconds,
                        observation.classification,
                        observation.patch_available_at_publication,
                        observation.event_observed,
                        observation.censored,
                        _iso(observation.censoring_date),
                        window.hhi if window else None,
                        window.top_1_share if window else None,
                    ]
                )
        return output.getvalue()

    def profile_document(self) -> dict[str, Any]:
        with session_scope(self.config.database, read_only=True) as session:
            info = {row.key: row.value for row in session.query(DatasetInfo).all()}
            exclusions = [
                {
                    "entity_type": row.entity_type,
                    "entity_id": row.entity_id,
                    "reason_code": row.reason_code,
                    "reason_detail": row.reason_detail,
                    "raw_object_sha256": row.source_raw_sha256,
                }
                for row in session.query(Exclusion).order_by(Exclusion.id)
            ]
            projects = session.query(Project).order_by(Project.id).all()
            project_documents = []
            for project in projects:
                observations = (
                    session.query(FixObservation)
                    .filter(FixObservation.project_id == project.id)
                    .order_by(FixObservation.id)
                    .all()
                )
                windows = (
                    session.query(ProjectWindow)
                    .filter(ProjectWindow.project_id == project.id)
                    .all()
                )
                summary = self._project_summary(project, observations, windows)
                vulnerabilities = [
                    self._vulnerability_details(session, project.id, observation)
                    for observation in observations
                ]
                project_documents.append(_legacy_project(summary, vulnerabilities))
        return {
            "schema_version": 1,
            "dataset": info,
            "research_notice": {
                "association_not_causation": True,
                "missing_advisory_does_not_imply_absence": True,
                "commit_share_is_not_release_authority": True,
            },
            "projects": project_documents,
            "exclusions": exclusions,
        }

    def _manifest(self) -> DatasetManifestView:
        path = self.config.processed_dir / "dataset-manifest.json"
        if not path.exists():
            raise SnapshotError(f"Dataset manifest does not exist: {path}; run obs build first")
        return DatasetManifestView.model_validate(json.loads(path.read_text(encoding="utf-8")))

    def _project_summary(
        self,
        project: Project,
        observations: list[FixObservation],
        windows: list[ProjectWindow],
    ) -> ProjectSummary:
        latest_window = max(windows, key=lambda row: row.window_end, default=None)
        return ProjectSummary(
            project_id=project.id,
            package_purl=project.package_purl,
            repository_url=project.repository_url,
            repository_mapping=RepositoryMappingView(
                method=project.mapping_method,
                status=project.mapping_status,
            ),
            coverage=CoverageView(
                vulnerabilities=len(observations),
                with_fixed_release_timestamp=sum(
                    row.fixed_release_at is not None for row in observations
                ),
                with_maintenance_window=len(windows),
                right_censored=sum(row.censored is True for row in observations),
                patch_available_at_publication=sum(
                    row.patch_available_at_publication is True for row in observations
                ),
            ),
            latest_hhi=latest_window.hhi if latest_window else None,
            latest_top_1_share=latest_window.top_1_share if latest_window else None,
        )

    def _vulnerability_summary(
        self,
        session: Session,
        project_id: str,
        observation: FixObservation,
    ) -> VulnerabilitySummary:
        vulnerability = session.get(Vulnerability, observation.vulnerability_id)
        if vulnerability is None:
            raise SnapshotError(f"Missing vulnerability {observation.vulnerability_id}")
        release = (
            session.get(Release, observation.fixed_release_id)
            if observation.fixed_release_id
            else None
        )
        return VulnerabilitySummary(
            project_id=project_id,
            vulnerability_id=vulnerability.id,
            aliases=vulnerability.aliases,
            publication=PublicationView(
                source=observation.publication_source,
                at=_datetime(observation.publication_at),
                ghsa_published_at=_datetime(vulnerability.ghsa_published_at),
                nvd_published_at=_datetime(vulnerability.nvd_published_at),
            ),
            fix_observation=_remediation_view(observation, release),
        )

    def _vulnerability_details(
        self,
        session: Session,
        project_id: str,
        observation: FixObservation,
    ) -> VulnerabilityDetails:
        summary = self._vulnerability_summary(session, project_id, observation)
        ranges = (
            session.query(AffectedRange)
            .filter(
                AffectedRange.vulnerability_id == observation.vulnerability_id,
                AffectedRange.package_purl == _project_package(session, project_id),
            )
            .order_by(AffectedRange.id)
            .all()
        )
        window = (
            session.query(ProjectWindow)
            .filter(
                ProjectWindow.project_id == project_id,
                ProjectWindow.vulnerability_id == observation.vulnerability_id,
            )
            .one_or_none()
        )
        evidence = (
            session.query(Evidence)
            .filter(
                Evidence.entity_type == "fix_observation",
                Evidence.entity_id == observation.id,
            )
            .order_by(Evidence.id)
            .all()
        )
        raw_paths = _raw_paths(self.config)
        return VulnerabilityDetails(
            **summary.model_dump(),
            severity=session.get(Vulnerability, observation.vulnerability_id).severity,  # type: ignore[union-attr]
            affected_ranges=[
                AffectedRangeView(
                    package_purl=value.package_purl,
                    range_type=value.range_type,
                    introduced=value.introduced,
                    fixed_version=value.fixed_version,
                    vulnerable_version_range=value.vulnerable_version_range,
                    source=value.source_name,
                    source_url=value.source_url,
                    raw_object_sha256=value.raw_sha256,
                    validation_status=value.validation_status,
                )
                for value in ranges
            ],
            maintenance_window=_window_view(window),
            evidence=[
                EvidenceView(
                    source_url=row.source_url,
                    raw_object_sha256=row.raw_object_sha256,
                    raw_storage_path=raw_paths.get(row.raw_object_sha256),
                    mapping_method=row.mapping_method,
                    extractor_version=row.extractor_version,
                    validation_status=row.validation_status,
                )
                for row in evidence
            ],
        )


def _project_package(session: Session, project_id: str) -> str:
    project = session.get(Project, project_id)
    if project is None:
        raise not_found("Project", project_id)
    return project.package_purl


def _remediation_view(observation: FixObservation, release: Release | None) -> RemediationView:
    display_status, display_delta = remediation_display(
        observation.classification,
        observation.signed_release_delta_seconds,
        observation.publication_source,
    )
    return RemediationView(
        classification=observation.classification,
        fixed_version=release.version if release else None,
        fixed_release_at=_datetime(observation.fixed_release_at),
        signed_release_delta_seconds=observation.signed_release_delta_seconds,
        patch_available_at_publication=observation.patch_available_at_publication,
        event_observed=observation.event_observed,
        censored=observation.censored,
        censoring_date=_datetime(observation.censoring_date),
        mapping_method=observation.mapping_method,
        mapping_validated=observation.mapping_validated,
        display_status=display_status,
        display_delta=display_delta,
    )


def _window_view(window: ProjectWindow | None) -> MaintenanceWindowView | None:
    if window is None:
        return None
    return MaintenanceWindowView(
        window_start=utc(window.window_start),
        window_end=utc(window.window_end),
        window_definition=window.window_definition,
        commit_count=window.commit_count,
        active_contributors=window.active_contributors,
        hhi=window.hhi,
        top_1_share=window.top_1_share,
        top_5_share=window.top_5_share,
        contributors_to_50pct=window.contributors_to_50pct,
        merge_commit_policy=window.merge_commit_policy,
        bot_policy_version=window.bot_policy_version,
        identity_map_version=window.identity_map_version,
        metric_version=window.metric_version,
        raw_object_sha256=window.raw_sha256,
        metric_notice="Commit-activity concentration; not release authority or a security score",
    )


def _raw_paths(config: LoadedConfig) -> dict[str, str]:
    _, entries = latest_snapshot(config.raw_dir, verify=False)
    return {entry.sha256: entry.storage_path for entry in entries}


def _group_by(values: list[Any], key: Any) -> dict[str, list[Any]]:
    groups: dict[str, list[Any]] = defaultdict(list)
    for value in values:
        groups[key(value)].append(value)
    return groups


def _legacy_project(
    summary: ProjectSummary,
    vulnerabilities: list[VulnerabilityDetails],
) -> dict[str, Any]:
    return {
        "project_id": summary.project_id,
        "package_purl": summary.package_purl,
        "repository_url": summary.repository_url,
        "repository_mapping": summary.repository_mapping.model_dump(mode="json"),
        "coverage": {
            "vulnerabilities": summary.coverage.vulnerabilities,
            "with_fixed_release_timestamp": summary.coverage.with_fixed_release_timestamp,
            "with_maintenance_window": summary.coverage.with_maintenance_window,
            "right_censored": summary.coverage.right_censored,
        },
        "vulnerabilities": [_legacy_vulnerability(value) for value in vulnerabilities],
    }


def _legacy_vulnerability(value: VulnerabilityDetails) -> dict[str, Any]:
    fix = value.fix_observation.model_dump(mode="json")
    window = value.maintenance_window.model_dump(mode="json") if value.maintenance_window else None
    return {
        "vulnerability_id": value.vulnerability_id,
        "aliases": value.aliases,
        "publication": value.publication.model_dump(mode="json"),
        "affected_ranges": [item.model_dump(mode="json") for item in value.affected_ranges],
        "evidence": [item.model_dump(mode="json") for item in value.evidence],
        "fix_observation": {key: fix[key] for key in _LEGACY_FIX_KEYS},
        "maintenance_window": (
            {key: window[key] for key in _LEGACY_WINDOW_KEYS} if window is not None else None
        ),
    }


def _datetime(value: datetime | None) -> datetime | None:
    return utc(value) if value is not None else None


def _iso(value: datetime | None) -> str | None:
    return utc(value).isoformat() if value is not None else None
