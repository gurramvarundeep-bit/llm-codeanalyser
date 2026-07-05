"""Observability report agent."""

from __future__ import annotations

from pathlib import Path

from agents.state import AnalysisState
from analyzer.result_manager import deserialize_paths, infer_repo_name
from analyzer.run_finalize import finalize_analysis_run


def run_observability_report(state: AnalysisState) -> AnalysisState:
    """Write observability and validation artifacts (finalize skipped if no analysis)."""
    config = state["config"]
    tracker = state.get("observability")
    errors = list(state.get("errors", []))
    project_analysis = state.get("project_analysis")
    result_paths = deserialize_paths(state.get("result_paths"))

    if tracker:
        tracker.start_stage("observability_report")

    try:
        if tracker and project_analysis is not None:
            repo_name = (
                result_paths.repo_name
                if result_paths
                else infer_repo_name(
                    resolved_path=Path(state.get("resolved_repo_path", "unknown")),
                    repo_url=state.get("repo_url"),
                )
            )
            finalize_analysis_run(
                result_paths=result_paths,
                project_analysis=project_analysis,
                tracker=tracker,
                repo_name=repo_name,
                repo_path=state.get("resolved_repo_path"),
                repo_url=state.get("repo_url"),
                mode=state.get("mode", "agentic"),
                started_at=state.get("run_started_at", ""),
                legacy_observability_path=config.observability_output_path
                if result_paths is None
                else None,
                command_examples=state.get("command_examples"),
            )
        elif tracker:
            tracker.write_report(config.observability_output_path)
    except Exception as exc:
        errors.append(f"observability_report: {exc}")
        if tracker:
            tracker.add_error("observability_report", str(exc))

    if tracker:
        tracker.end_stage("observability_report")

    return {"errors": errors}
