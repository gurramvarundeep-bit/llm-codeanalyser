"""Architecture summary agent."""

from __future__ import annotations

from pathlib import Path

from agents.state import AnalysisState
from analyzer.llm_client import should_use_llm, summarize_architecture
from analyzer.merger import build_project_analysis


def run_architecture_summary(state: AnalysisState) -> AnalysisState:
    """Build project analysis with architecture and overview summaries."""
    config = state["config"]
    mode = state.get("mode", "agentic")
    tracker = state.get("observability")
    errors = list(state.get("errors", []))

    if tracker:
        tracker.start_stage("architecture_summary")

    parsed_classes = state.get("parsed_classes", [])
    endpoints = state.get("endpoints", [])
    chunks = state.get("chunks", [])
    llm_results = state.get("llm_results", [])
    repo_path = Path(state.get("resolved_repo_path", "."))
    project_name = repo_path.name or "unknown"

    llm_project_summary = next(
        (r for r in llm_results if r.get("type") == "project"),
        {},
    )
    llm_architecture_summary: dict = {}

    use_llm, _ = should_use_llm(mode, config)
    if use_llm:
        try:
            context = f"Classes: {len(parsed_classes)}, Endpoints: {len(endpoints)}"
            llm_architecture_summary = summarize_architecture(context, config, mode=mode)
            if tracker:
                tracker.increment("llm_calls")
                if llm_architecture_summary.get("error"):
                    tracker.increment("llm_failures")
        except Exception as exc:
            errors.append(f"architecture_summary: {exc}")
            if tracker:
                tracker.increment("llm_failures")
                tracker.add_error("architecture_summary", str(exc))

    try:
        project_analysis = build_project_analysis(
            project_name=project_name,
            repo_path=repo_path,
            mode=mode,
            config=config,
            parsed_classes=parsed_classes,
            endpoints=endpoints,
            chunks=chunks,
            llm_project_summary=llm_project_summary,
            llm_architecture_summary=llm_architecture_summary,
            errors=errors,
        )
    except Exception as exc:
        errors.append(f"architecture_summary: {exc}")
        if tracker:
            tracker.add_error("architecture_summary", str(exc))
        project_analysis = None

    if tracker:
        tracker.end_stage("architecture_summary")

    return {"project_analysis": project_analysis, "errors": errors}
