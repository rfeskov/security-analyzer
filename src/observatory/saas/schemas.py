from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Any

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from observatory import __version__


class RequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ResponseModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class RecordResponse(ResponseModel):
    created_at: datetime

    @field_validator("created_at", mode="after")
    def normalize_created_at(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)


class HealthResponse(ResponseModel):
    status: str = "ok"
    service: str = "dependency-security-saas"
    version: str = __version__


class MeResponse(ResponseModel):
    tenant_id: str
    organization: str
    plan: str
    analysis_limit: int
    analyses_used: int
    analyses_remaining: int


class ProjectCreateRequest(RequestModel):
    name: str = Field(min_length=1, max_length=100)


class ProjectResponse(RecordResponse):
    id: str
    name: str


PackageName = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=64,
        pattern=r"^[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?$",
    ),
]
PackageVersion = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=64),
]


class SyntheticNode(RequestModel):
    name: PackageName
    version: PackageVersion


class SyntheticEdge(RequestModel):
    from_node: int = Field(ge=0)
    to_node: int = Field(ge=0)
    requirement: str = Field(default="", max_length=200)


class SyntheticManifest(RequestModel):
    nodes: list[SyntheticNode] = Field(min_length=1, max_length=50)
    edges: list[SyntheticEdge] = Field(default_factory=list, max_length=500)

    @model_validator(mode="after")
    def validate_edge_bounds(self) -> SyntheticManifest:
        for edge in self.edges:
            if edge.from_node >= len(self.nodes) or edge.to_node >= len(self.nodes):
                raise ValueError("Dependency edge references a missing node")
        return self


class AnalysisCreateRequest(RequestModel):
    manifest: SyntheticManifest


class AnalysisResponse(RecordResponse):
    id: str
    project_id: str
    status: str
    input: dict[str, Any]
    report: dict[str, Any]
