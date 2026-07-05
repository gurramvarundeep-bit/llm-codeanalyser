"""Static analysis agent."""

from __future__ import annotations

from pathlib import Path

from agents.state import AnalysisState
from analyzer.java_parser import parse_java_file


def run_static_analysis(state: AnalysisState) -> AnalysisState:
    """Parse Java files and extract structured metadata."""
    tracker = state.get("observability")
    errors = list(state.get("errors", []))
    repo_path = Path(state.get("resolved_repo_path", ""))
    files = state.get("files", [])

    if tracker:
        tracker.start_stage("static_analysis")

    parsed_classes: list[dict] = []
    java_count = 0
    try:
        for file_str in files:
            file_path = Path(file_str)
            if file_path.suffix.lower() != ".java":
                continue
            java_count += 1
            parsed_classes.extend(parse_java_file(file_path, repo_path))

        if tracker:
            tracker.set_metric("files_analyzed", java_count)
            tracker.set_metric("classes_discovered", len(parsed_classes))
            tracker.set_metric(
                "methods_discovered",
                sum(len(c.get("methods", [])) for c in parsed_classes),
            )
    except Exception as exc:
        errors.append(f"static_analysis: {exc}")
        if tracker:
            tracker.add_error("static_analysis", str(exc))

    if tracker:
        tracker.end_stage("static_analysis")

    return {"parsed_classes": parsed_classes, "errors": errors}
