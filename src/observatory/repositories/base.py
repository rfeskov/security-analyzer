from __future__ import annotations

from typing import Protocol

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


class ReportRepository(Protocol):
    def list_snapshots(self) -> list[SnapshotSummary]: ...

    def get_snapshot(self, run_id: str) -> SnapshotSummary: ...

    def get_manifest(self, run_id: str) -> DatasetManifestView: ...

    def get_overview(self, run_id: str) -> OverviewView: ...

    def list_projects(
        self,
        run_id: str,
        *,
        offset: int = 0,
        limit: int = 50,
        search: str | None = None,
        classification: str | None = None,
        mapping_status: str | None = None,
    ) -> Page[ProjectSummary]: ...

    def get_project(self, run_id: str, project_id: str) -> ProjectDetails: ...

    def list_vulnerabilities(
        self,
        run_id: str,
        project_id: str,
        *,
        offset: int = 0,
        limit: int = 50,
        classification: str | None = None,
    ) -> Page[VulnerabilitySummary]: ...

    def get_vulnerability(
        self,
        run_id: str,
        vulnerability_id: str,
        *,
        project_id: str | None = None,
    ) -> VulnerabilityDetails: ...

    def get_validation(self, run_id: str) -> ValidationView: ...

    def list_exclusions(
        self,
        run_id: str,
        *,
        offset: int = 0,
        limit: int = 100,
    ) -> Page[ExclusionView]: ...

    def export_observations_csv(self, run_id: str) -> str: ...

    def close(self) -> None: ...
