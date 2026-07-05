"""Validation agent."""

from __future__ import annotations

from pathlib import Path

from agents.state import AnalysisState
from analyzer.result_manager import deserialize_paths, infer_repo_name
from analyzer.schemas import ProjectAnalysis, ValidationReport, build_empty_project_analysis
from analyzer.validation import validate_analysis


def run_validation(state: AnalysisState) -> AnalysisState:
    """Validate analysis quality and attach a validation report to state."""
    tracker = state.get("observability")
    errors = list(state.get("errors", []))
    project_analysis = state.get("project_analysis")
    mode = state.get("mode", "agentic")
    result_paths = deserialize_paths(state.get("result_paths"))
    repo_name = (
        result_paths.repo_name
        if result_paths
        else infer_repo_name(
            resolved_path=Path(state.get("resolved_repo_path", "unknown")),
            repo_url=state.get("repo_url"),
        )
    )

    if tracker:
        tracker.start_stage("validation")

    validation_report: ValidationReport | None = None
    try:
        if project_analysis is None:
            raise ValueError("project_analysis is missing")
        if isinstance(project_analysis, ProjectAnalysis):
            validated = project_analysis
        else:
            validated = ProjectAnalysis.model_validate(project_analysis)
        project_analysis = validated
        validation_report = validate_analysis(
            validated,
            repo_name=repo_name,
            mode=mode,
            observability=tracker,
        )
    except Exception as exc:
        errors.append(f"validation: {exc}")
        if tracker:
            tracker.add_error("validation", str(exc))
            tracker.increment("validation_errors")
        project_analysis = build_empty_project_analysis(repo_name)
        project_analysis.analysis_metadata.errors = errors
        validation_report = validate_analysis(
            project_analysis,
            repo_name=repo_name,
            mode=mode,
            observability=tracker,
        )

    if tracker:
        tracker.end_stage("validation")

    return {
        "project_analysis": project_analysis,
        "validation_report": validation_report.model_dump(mode="json")
        if validation_report
        else None,
        "errors": errors,
    }
