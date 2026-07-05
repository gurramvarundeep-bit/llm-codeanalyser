"""Direct analysis pipeline for standard and no-llm modes."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from analyzer.chunker import create_chunks, estimate_tokens
from analyzer.config import AnalyzerConfig
from analyzer.file_filter import discover_files
from analyzer.java_parser import parse_java_file
from analyzer.json_writer import write_json
from analyzer.llm_client import (
    log_llm_skip_reason,
    prioritize_chunks_for_llm,
    should_use_llm,
    summarize_architecture,
    summarize_chunk,
    summarize_project,
    try_deep_agent_summarize,
)
from analyzer.merger import build_project_analysis, extract_endpoints_from_classes
from analyzer.observability import ObservabilityTracker
from analyzer.repo_loader import resolve_repo_path
from analyzer.run_finalize import finalize_analysis_run
from analyzer.result_manager import RunResultPaths, infer_repo_name
from analyzer.schemas import ValidationReport
from rich.console import Console

console = Console()


def run_direct_pipeline(
    config: AnalyzerConfig,
    *,
    repo_path: str | None = None,
    repo_url: str | None = None,
    force_clone: bool = False,
    mode: str = "no-llm",
    output_path: Path | None = None,
    result_paths: RunResultPaths | None = None,
    started_at: str | None = None,
    command_examples: list[str] | None = None,
) -> tuple[dict[str, Any], ObservabilityTracker, ValidationReport]:
    """Run the full analysis pipeline without LangGraph."""
    from datetime import datetime, timezone

    tracker = ObservabilityTracker(mode=mode)
    errors: list[str] = []
    if result_paths is not None:
        output = result_paths.analysis_path
    else:
        output = output_path or config.default_output_path
    run_started_at = started_at or datetime.now(timezone.utc).isoformat()

    use_llm, skip_reason = should_use_llm(mode, config)
    if not use_llm:
        log_llm_skip_reason(mode, config)
        if skip_reason:
            tracker.set_metric("llm_skipped_reason", skip_reason)

    tracker.start_stage("repo_intake")
    try:
        resolved = resolve_repo_path(
            config,
            repo_path=repo_path,
            repo_url=repo_url,
            force_clone=force_clone,
        )
    except Exception as exc:
        errors.append(f"repo_intake: {exc}")
        tracker.add_error("repo_intake", str(exc))
        tracker.end_stage("repo_intake")
        raise
    tracker.end_stage("repo_intake")

    project_name = resolved.name

    tracker.start_stage("file_discovery")
    files = discover_files(resolved, config)
    tracker.set_metric("files_discovered", len(files))
    tracker.end_stage("file_discovery")

    tracker.start_stage("static_analysis")
    parsed_classes: list[dict[str, Any]] = []
    java_files = [f for f in files if f.suffix.lower() == ".java"]
    for file_path in java_files:
        parsed_classes.extend(parse_java_file(file_path, resolved))
    tracker.set_metric("files_analyzed", len(java_files))
    tracker.set_metric("classes_discovered", len(parsed_classes))
    method_count = sum(len(c.get("methods", [])) for c in parsed_classes)
    tracker.set_metric("methods_discovered", method_count)
    tracker.end_stage("static_analysis")

    tracker.start_stage("complexity_enrichment")
    tracker.end_stage("complexity_enrichment")

    tracker.start_stage("chunk_planning")
    chunks = create_chunks(files, resolved, config)
    tracker.set_metric("chunks_created", len(chunks))
    tracker.set_metric(
        "estimated_tokens",
        sum(estimate_tokens(c.get("content", ""), config.openai_model) for c in chunks),
    )
    tracker.end_stage("chunk_planning")

    endpoints = extract_endpoints_from_classes(parsed_classes)
    tracker.set_metric("endpoints_discovered", len(endpoints))

    llm_results: list[dict[str, Any]] = []
    llm_project_summary: dict[str, Any] = {}
    llm_architecture_summary: dict[str, Any] = {}

    tracker.start_stage("llm_knowledge")
    if use_llm:
        static_context = _build_static_context(parsed_classes, endpoints, chunks)
        prioritized_chunks = prioritize_chunks_for_llm(chunks, parsed_classes, config)
        tracker.set_metric("llm_chunks_selected", len(prioritized_chunks))
        console.print(
            f"[blue]LLM enrichment:[/blue] processing {len(prioritized_chunks)} of "
            f"{len(chunks)} chunks (max {config.max_llm_chunks})"
        )

        try:
            llm_project_summary = summarize_project(static_context, config, mode=mode)
            tracker.increment("llm_calls")
            if llm_project_summary.get("error"):
                tracker.increment("llm_failures")
        except Exception as exc:
            errors.append(f"llm_project: {exc}")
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
                llm_results.append(result)
                tracker.increment("llm_calls")
                if result.get("error"):
                    tracker.increment("llm_failures")
            except Exception as exc:
                errors.append(f"llm_chunk: {exc}")
                tracker.increment("llm_failures")
                tracker.add_error("llm_knowledge", str(exc))

        try:
            llm_architecture_summary = summarize_architecture(static_context, config, mode=mode)
            tracker.increment("llm_calls")
            if llm_architecture_summary.get("error"):
                tracker.increment("llm_failures")
        except Exception as exc:
            errors.append(f"llm_architecture: {exc}")
            tracker.increment("llm_failures")
            tracker.add_error("architecture_summary", str(exc))

    tracker.end_stage("llm_knowledge")

    tracker.start_stage("endpoint_normalization")
    tracker.end_stage("endpoint_normalization")

    tracker.start_stage("architecture_summary")
    tracker.end_stage("architecture_summary")

    tracker.start_stage("validation")
    tracker.end_stage("validation")

    tracker.start_stage("json_assembly")
    project_analysis = build_project_analysis(
        project_name=project_name,
        repo_path=resolved,
        mode=mode,
        config=config,
        parsed_classes=parsed_classes,
        endpoints=endpoints,
        chunks=chunks,
        llm_project_summary=llm_project_summary,
        llm_architecture_summary=llm_architecture_summary,
        errors=errors,
    )
    write_json(project_analysis, output)
    tracker.add_output_path(output)
    tracker.end_stage("json_assembly")

    tracker.start_stage("observability_report")
    repo_name = (
        result_paths.repo_name
        if result_paths is not None
        else infer_repo_name(resolved_path=resolved, repo_url=repo_url)
    )
    validation = finalize_analysis_run(
        result_paths=result_paths,
        project_analysis=project_analysis,
        tracker=tracker,
        repo_name=repo_name,
        repo_path=str(resolved),
        repo_url=repo_url,
        mode=mode,
        started_at=run_started_at,
        legacy_observability_path=config.observability_output_path
        if result_paths is None
        else None,
        command_examples=command_examples,
    )
    tracker.end_stage("observability_report")

    return project_analysis.model_dump(mode="json"), tracker, validation


def _build_static_context(
    parsed_classes: list[dict[str, Any]],
    endpoints: list[dict[str, Any]],
    chunks: list[dict[str, Any]],
) -> str:
    class_names = [c.get("name", "") for c in parsed_classes[:50]]
    endpoint_lines = [
        f"{ep.get('http_method')} {ep.get('full_path')}" for ep in endpoints[:50]
    ]
    chunk_files = [c.get("file_path", "") for c in chunks[:30]]
    return (
        f"Classes: {', '.join(class_names)}\n"
        f"Endpoints: {'; '.join(endpoint_lines)}\n"
        f"Files: {', '.join(chunk_files)}"
    )
