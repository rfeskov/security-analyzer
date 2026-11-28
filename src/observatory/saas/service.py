from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import uuid4

from packaging.utils import canonicalize_name
from sqlalchemy import select
from sqlalchemy.orm import Session

from observatory.metrics.dependencies import analyze_dependency_graph
from observatory.saas.fixtures import SYNTHETIC_ADVISORIES
from observatory.saas.models import SaaSAnalysis, SaaSProject
from observatory.saas.schemas import AnalysisResponse, SyntheticManifest
from observatory.schemas import (
    DepsDevDependencyGraph,
    DepsDevGraphEdge,
    DepsDevGraphNode,
    DepsDevVersion,
    DepsDevVersionKey,
)


@dataclass(frozen=True)
class TenantContext:
    id: str
    organization: str
    plan: str
    analysis_limit: int
    analyses_used: int


def new_identifier() -> str:
    return uuid4().hex


def utc_now() -> datetime:
    return datetime.now(UTC)


def project_for_tenant(
    session: Session,
    project_id: str,
    tenant_id: str,
) -> SaaSProject | None:
    return session.scalar(
        select(SaaSProject).where(
            SaaSProject.id == project_id,
            SaaSProject.tenant_id == tenant_id,
        )
    )


def analysis_for_tenant(
    session: Session,
    analysis_id: str,
    tenant_id: str,
) -> SaaSAnalysis | None:
    return session.scalar(
        select(SaaSAnalysis).where(
            SaaSAnalysis.id == analysis_id,
            SaaSAnalysis.tenant_id == tenant_id,
        )
    )


def analysis_response(analysis: SaaSAnalysis) -> AnalysisResponse:
    return AnalysisResponse(
        id=analysis.id,
        project_id=analysis.project_id,
        status=analysis.status,
        input=analysis.input_json,
        report=analysis.report_json,
        created_at=analysis.created_at,
    )


def build_synthetic_report(manifest: SyntheticManifest) -> dict:
    direct_targets = {edge.to_node for edge in manifest.edges if edge.from_node == 0}
    nodes: list[DepsDevGraphNode] = []
    versions: dict[int, DepsDevVersion | None] = {}
    for index, node in enumerate(manifest.nodes):
        name = canonicalize_name(node.name)
        key = DepsDevVersionKey(system="PYPI", name=name, version=node.version)
        relation = "SELF" if index == 0 else "DIRECT" if index in direct_targets else "INDIRECT"
        nodes.append(DepsDevGraphNode(versionKey=key, relation=relation))
        advisories = SYNTHETIC_ADVISORIES.get((name, node.version), [])
        versions[index] = DepsDevVersion(
            versionKey=key,
            advisoryKeys=[{"id": advisory_id} for advisory_id in advisories],
        )
    graph = DepsDevDependencyGraph(
        nodes=nodes,
        edges=[
            DepsDevGraphEdge(
                fromNode=edge.from_node,
                toNode=edge.to_node,
                requirement=edge.requirement,
            )
            for edge in manifest.edges
        ],
    )
    analysis = analyze_dependency_graph(graph, versions)
    return {
        "schema_version": "saas-synthetic-graph-v1",
        "synthetic": True,
        "advisory_catalog": "builtin-synthetic-v1",
        **analysis,
        "status": "complete",
        "resolution": {
            "kind": "tenant-provided synthetic manifest",
            "complete": True,
            "errors": [],
        },
        "coverage": {
            "advisory_metadata_complete": True,
            "version_node_count": len(nodes),
            "available_version_metadata_count": len(nodes),
            "errors": [],
        },
        "limitations": [
            "All packages and advisories are synthetic and describe no real project.",
            "No external vulnerability database or live dependency resolver is queried.",
            "A dependency path is structural and does not demonstrate exploitability.",
        ],
    }
