from __future__ import annotations

from observatory.config import LoadedConfig
from observatory.presentation.dto import (
    DatasetManifestView,
    ExclusionView,
    OverviewView,
    Page,
    ProjectDetails,
    ProjectSummary,
    SnapshotSummary,
    ValidationView,
    VulnerabilityDetails,
    VulnerabilitySummary,
)
from observatory.query.service import ReportQueryService


class LocalReportRepository:
    def __init__(self, config: LoadedConfig) -> None:
        self.service = ReportQueryService(config)

    def list_snapshots(self) -> list[SnapshotSummary]:
        return self.service.list_snapshots()

    def get_snapshot(self, run_id: str) -> SnapshotSummary:
        return self.service.get_snapshot(run_id)

    def get_manifest(self, run_id: str) -> DatasetManifestView:
        return self.service.get_manifest(run_id)

    def get_overview(self, run_id: str) -> OverviewView:
        return self.service.get_overview(run_id)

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
        return self.service.list_projects(
            run_id,
            offset=offset,
            limit=limit,
            search=search,
            classification=classification,
            mapping_status=mapping_status,
        )

    def get_project(self, run_id: str, project_id: str) -> ProjectDetails:
        return self.service.get_project(run_id, project_id)

    def list_vulnerabilities(
        self,
        run_id: str,
        project_id: str,
        *,
        offset: int = 0,
        limit: int = 50,
        classification: str | None = None,
    ) -> Page[VulnerabilitySummary]:
        return self.service.list_vulnerabilities(
            run_id,
            project_id,
            offset=offset,
            limit=limit,
            classification=classification,
        )

    def get_vulnerability(
        self,
        run_id: str,
        vulnerability_id: str,
        *,
        project_id: str | None = None,
    ) -> VulnerabilityDetails:
        return self.service.get_vulnerability(
            run_id,
            vulnerability_id,
            project_id=project_id,
        )

    def get_validation(self, run_id: str) -> ValidationView:
        return self.service.get_validation(run_id)

    def list_exclusions(
        self,
        run_id: str,
        *,
        offset: int = 0,
        limit: int = 100,
    ) -> Page[ExclusionView]:
        return self.service.list_exclusions(run_id, offset=offset, limit=limit)

    def export_observations_csv(self, run_id: str) -> str:
        return self.service.export_observations_csv(run_id)

    def close(self) -> None:
        return None
