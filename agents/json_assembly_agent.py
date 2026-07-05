"""JSON assembly agent."""

from __future__ import annotations

from pathlib import Path

from agents.state import AnalysisState
from analyzer.json_writer import write_json
from analyzer.schemas import ProjectAnalysis, build_empty_project_analysis


def run_json_assembly(state: AnalysisState) -> AnalysisState:
    """Write the final analysis JSON to disk."""
    tracker = state.get("observability")
    errors = list(state.get("errors", []))
    output_path = Path(state.get("output_path", "outputs/analysis.json"))
    project_analysis = state.get("project_analysis")

    if tracker:
        tracker.start_stage("json_assembly")

    try:
        if project_analysis is None:
            repo_name = Path(state.get("resolved_repo_path", "unknown")).name
            project_analysis = build_empty_project_analysis(repo_name)

        if not isinstance(project_analysis, ProjectAnalysis):
            project_analysis = ProjectAnalysis.model_validate(project_analysis)

        write_json(project_analysis, output_path)
        if tracker:
            tracker.add_output_path(output_path)
    except Exception as exc:
        errors.append(f"json_assembly: {exc}")
        if tracker:
            tracker.add_error("json_assembly", str(exc))

    if tracker:
        tracker.end_stage("json_assembly")

    return {"project_analysis": project_analysis, "errors": errors}
