"""Shared LangGraph state for the analysis workflow."""

from __future__ import annotations

from typing import Any, TypedDict

from analyzer.config import AnalyzerConfig
from analyzer.observability import ObservabilityTracker
from analyzer.schemas import ProjectAnalysis


class AnalysisState(TypedDict, total=False):
    """State carried through the LangGraph workflow."""

    config: AnalyzerConfig
    repo_path: str | None
    repo_url: str | None
    force_clone: bool
    mode: str
    output_path: str
    result_paths: dict[str, str] | None
    run_started_at: str
    command_examples: list[str]
    resolved_repo_path: str
    files: list[str]
    parsed_classes: list[dict[str, Any]]
    endpoints: list[dict[str, Any]]
    chunks: list[dict[str, Any]]
    llm_results: list[dict[str, Any]]
    project_analysis: ProjectAnalysis | dict[str, Any] | None
    validation_report: dict[str, Any] | None
    observability: ObservabilityTracker | None
    errors: list[str]


def create_initial_state(
    config: AnalyzerConfig,
    *,
    repo_path: str | None = None,
    repo_url: str | None = None,
    force_clone: bool = False,
    mode: str = "agentic",
    output_path: str | None = None,
    result_paths: dict[str, str] | None = None,
    run_started_at: str = "",
    command_examples: list[str] | None = None,
) -> AnalysisState:
    """Build the initial state for a new analysis run."""
    return AnalysisState(
        config=config,
        repo_path=repo_path,
        repo_url=repo_url,
        force_clone=force_clone,
        mode=mode,
        output_path=output_path or str(config.default_output_path),
        result_paths=result_paths,
        run_started_at=run_started_at,
        command_examples=command_examples or [],
        resolved_repo_path="",
        files=[],
        parsed_classes=[],
        endpoints=[],
        chunks=[],
        llm_results=[],
        project_analysis=None,
        validation_report=None,
        observability=ObservabilityTracker(mode=mode),
        errors=[],
    )
