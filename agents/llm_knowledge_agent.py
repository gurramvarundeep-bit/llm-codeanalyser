"""LLM knowledge enrichment agent."""

from __future__ import annotations

from agents.state import AnalysisState
from analyzer.llm_client import (
    log_llm_skip_reason,
    prioritize_chunks_for_llm,
    should_use_llm,
    summarize_chunk,
    summarize_project,
    try_deep_agent_summarize,
)
from rich.console import Console

console = Console()


def run_llm_knowledge(state: AnalysisState) -> AnalysisState:
    """Enrich analysis with optional LLM summaries."""
    config = state["config"]
    mode = state.get("mode", "agentic")
    tracker = state.get("observability")
    errors = list(state.get("errors", []))
    chunks = state.get("chunks", [])
    parsed_classes = state.get("parsed_classes", [])

    if tracker:
        tracker.start_stage("llm_knowledge")

    llm_results: list[dict] = []
    use_llm, skip_reason = should_use_llm(mode, config)

    if not use_llm:
        skip_reason = log_llm_skip_reason(mode, config) or skip_reason
        if tracker and skip_reason:
            tracker.set_metric("llm_skipped_reason", skip_reason)
    else:
        static_context = _build_context(parsed_classes, chunks)
        prioritized_chunks = prioritize_chunks_for_llm(chunks, parsed_classes, config)
        if tracker:
            tracker.set_metric("llm_chunks_selected", len(prioritized_chunks))
        console.print(
            f"[blue]LLM enrichment:[/blue] processing {len(prioritized_chunks)} of "
            f"{len(chunks)} chunks (max {config.max_llm_chunks})"
        )

        try:
            project_summary = summarize_project(static_context, config, mode=mode)
            llm_results.append({"type": "project", **project_summary})
            if tracker:
                tracker.increment("llm_calls")
                if project_summary.get("error"):
                    tracker.increment("llm_failures")
        except Exception as exc:
            errors.append(f"llm_knowledge: {exc}")
            if tracker:
                tracker.increment("llm_failures")
                tracker.add_error("llm_knowledge", str(exc))

        for chunk in prioritized_chunks:
            try:
                if config.enable_deep_agent:
                    result = try_deep_agent_summarize(chunk, config, mode=mode)
                    if result is None:
                        result = summarize_chunk(chunk, config, mode=mode)
                else:
                    result = summarize_chunk(chunk, config, mode=mode)
                llm_results.append({"type": "chunk", "chunk_id": chunk.get("chunk_id"), **result})
                if tracker:
                    tracker.increment("llm_calls")
                    if result.get("error"):
                        tracker.increment("llm_failures")
            except Exception as exc:
                errors.append(f"llm_chunk: {exc}")
                if tracker:
                    tracker.increment("llm_failures")
                    tracker.add_error("llm_knowledge", str(exc))

    if tracker:
        tracker.end_stage("llm_knowledge")

    return {"llm_results": llm_results, "errors": errors}


def _build_context(parsed_classes: list[dict], chunks: list[dict]) -> str:
    class_names = [c.get("name", "") for c in parsed_classes[:40]]
    files = [c.get("file_path", "") for c in chunks[:20]]
    return f"Classes: {', '.join(class_names)}\nFiles: {', '.join(files)}"
