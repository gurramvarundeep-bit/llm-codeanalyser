"""File discovery agent."""

from __future__ import annotations

from pathlib import Path

from agents.state import AnalysisState
from analyzer.file_filter import discover_files


def run_file_discovery(state: AnalysisState) -> AnalysisState:
    """Discover analyzable files in the repository."""
    config = state["config"]
    tracker = state.get("observability")
    errors = list(state.get("errors", []))
    repo_path = state.get("resolved_repo_path", "")

    if tracker:
        tracker.start_stage("file_discovery")

    files: list[str] = []
    try:
        if not repo_path:
            raise ValueError("resolved_repo_path is missing")
        discovered = discover_files(Path(repo_path), config)
        files = [str(f) for f in discovered]
        if tracker:
            tracker.set_metric("files_discovered", len(files))
    except Exception as exc:
        errors.append(f"file_discovery: {exc}")
        if tracker:
            tracker.add_error("file_discovery", str(exc))

    if tracker:
        tracker.end_stage("file_discovery")

    return {"files": files, "errors": errors}
