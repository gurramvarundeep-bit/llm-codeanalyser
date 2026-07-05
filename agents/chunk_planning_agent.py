"""Chunk planning agent."""

from __future__ import annotations

from pathlib import Path

from agents.state import AnalysisState
from analyzer.chunker import create_chunks, estimate_tokens


def run_chunk_planning(state: AnalysisState) -> AnalysisState:
    """Create token-aware chunks for optional LLM enrichment."""
    config = state["config"]
    tracker = state.get("observability")
    errors = list(state.get("errors", []))
    repo_path = Path(state.get("resolved_repo_path", ""))
    files = [Path(f) for f in state.get("files", [])]

    if tracker:
        tracker.start_stage("chunk_planning")

    chunks: list[dict] = []
    try:
        chunks = create_chunks(files, repo_path, config)
        if tracker:
            tracker.set_metric("chunks_created", len(chunks))
            tracker.set_metric(
                "estimated_tokens",
                sum(estimate_tokens(c.get("content", ""), config.openai_model) for c in chunks),
            )
    except Exception as exc:
        errors.append(f"chunk_planning: {exc}")
        if tracker:
            tracker.add_error("chunk_planning", str(exc))

    if tracker:
        tracker.end_stage("chunk_planning")

    return {"chunks": chunks, "errors": errors}
