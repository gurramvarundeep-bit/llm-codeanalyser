"""Pydantic schemas for structured analysis output."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field


class AnalysisMetadata(BaseModel):
    project_name: str = ""
    repo_path: str = ""
    analysis_mode: str = "no-llm"
    llm_provider: str = "none"
    model: str = ""
    generated_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    total_files_analyzed: int = 0
    total_classes: int = 0
    total_methods: int = 0
    total_endpoints: int = 0
    total_chunks: int = 0
    errors: list[str] = Field(default_factory=list)


class ProjectOverview(BaseModel):
    purpose: str = ""
    business_domain: str = ""
    primary_functionality: list[str] = Field(default_factory=list)
    technology_stack: list[str] = Field(default_factory=list)
    base_url: str = ""


class ArchitectureSummary(BaseModel):
    style: str = ""
    layers: list[str] = Field(default_factory=list)
    patterns: list[str] = Field(default_factory=list)
    security_model: list[str] = Field(default_factory=list)
    data_access_patterns: list[str] = Field(default_factory=list)
    observability: list[str] = Field(default_factory=list)


class ModuleAnalysis(BaseModel):
    name: str = ""
    package: str = ""
    description: str = ""
    class_count: int = 0


class MethodAnalysis(BaseModel):
    class_name: str = ""
    method_name: str = ""
    signature: str = ""
    return_type: str = ""
    parameters: list[str] = Field(default_factory=list)
    visibility: str = ""
    annotations: list[str] = Field(default_factory=list)
    complexity_score: int = 0
    complexity_level: str = "low"
    summary: str = ""
    file_path: str = ""


class EndpointAnalysis(BaseModel):
    http_method: str = ""
    path: str = ""
    full_path: str = ""
    controller: str = ""
    handler_method: str = ""
    security_roles: list[str] = Field(default_factory=list)
    summary: str = ""


class ClassAnalysis(BaseModel):
    name: str = ""
    package: str = ""
    class_type: str = "unknown"
    file_path: str = ""
    annotations: list[str] = Field(default_factory=list)
    methods: list[MethodAnalysis] = Field(default_factory=list)
    summary: str = ""
    responsibilities: list[str] = Field(default_factory=list)


class ComplexitySummary(BaseModel):
    low: int = 0
    medium: int = 0
    high: int = 0
    highest_complexity_methods: list[MethodAnalysis] = Field(default_factory=list)


class DependencyAnalysis(BaseModel):
    name: str = ""
    version: str = ""
    source_file: str = ""


class ProjectAnalysis(BaseModel):
    analysis_metadata: AnalysisMetadata = Field(default_factory=AnalysisMetadata)
    project_overview: ProjectOverview = Field(default_factory=ProjectOverview)
    architecture: ArchitectureSummary = Field(default_factory=ArchitectureSummary)
    modules: list[ModuleAnalysis] = Field(default_factory=list)
    classes: list[ClassAnalysis] = Field(default_factory=list)
    api_endpoints: list[EndpointAnalysis] = Field(default_factory=list)
    key_methods: list[MethodAnalysis] = Field(default_factory=list)
    complexity_summary: ComplexitySummary = Field(default_factory=ComplexitySummary)
    dependencies: list[DependencyAnalysis] = Field(default_factory=list)
    noteworthy_aspects: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


def build_empty_project_analysis(project_name: str) -> ProjectAnalysis:
    """Create a valid empty analysis shell for a project."""
    return ProjectAnalysis(
        analysis_metadata=AnalysisMetadata(project_name=project_name),
    )


def project_analysis_to_dict(analysis: ProjectAnalysis) -> dict[str, Any]:
    """Serialize a ProjectAnalysis to a JSON-compatible dict."""
    return analysis.model_dump(mode="json")


class ValidationReport(BaseModel):
    """Quality and coverage validation output for a single analysis run."""

    repo_name: str = ""
    analysis_mode: str = "no-llm"
    overall_score: int = 0
    status: str = "fail"
    summary: str = ""
    quality_gates: dict[str, bool] = Field(default_factory=dict)
    coverage_metrics: dict[str, int | float] = Field(default_factory=dict)
    quality_metrics: dict[str, int | float | dict[str, int]] = Field(default_factory=dict)
    complexity_metrics: dict[str, Any] = Field(default_factory=dict)
    llm_metrics: dict[str, int | float | str | bool] = Field(default_factory=dict)
    improvement_opportunities: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
