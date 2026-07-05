"""Repository intake agent."""

from __future__ import annotations

from pathlib import Path

from agents.state import AnalysisState
from analyzer.repo_loader import resolve_repo_path


def run_repo_intake(state: AnalysisState) -> AnalysisState:
    """Resolve local or remote repository path."""
    config = state["config"]
    tracker = state.get("observability")
    errors = list(state.get("errors", []))

    if tracker:
        tracker.start_stage("repo_intake")

    try:
        resolved = resolve_repo_path(
            config,
            repo_path=state.get("repo_path"),
            repo_url=state.get("repo_url"),
            force_clone=state.get("force_clone", False),
        )
        update: AnalysisState = {"resolved_repo_path": str(resolved)}
    except Exception as exc:
        errors.append(f"repo_intake: {exc}")
        if tracker:
            tracker.add_error("repo_intake", str(exc))
        update = {"resolved_repo_path": ""}
    else:
        update = {"resolved_repo_path": str(Path(resolved))}

    if tracker:
        tracker.end_stage("repo_intake")

    update["errors"] = errors
    return update
