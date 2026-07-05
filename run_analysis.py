#!/usr/bin/env python3
"""CLI entry point for codebase LLM analysis."""

from __future__ import annotations

import argparse
import sys
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

from rich.console import Console

from agents.graph import run_agentic_analysis
from agents.state import create_initial_state
from analyzer.config import AnalyzerConfig, get_config
from analyzer.pipeline import run_direct_pipeline
from analyzer.repo_loader import resolve_repo_path
from analyzer.result_manager import (
    infer_repo_name,
    serialize_paths,
    setup_run_paths,
)

console = Console()


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Analyze a GitHub or local codebase and emit structured JSON."
    )
    parser.add_argument("--repo-path", help="Path to a local repository")
    parser.add_argument("--repo-url", help="GitHub repository URL to clone and analyze")
    parser.add_argument(
        "--mode",
        choices=["no-llm", "standard", "agentic"],
        default="no-llm",
        help="Analysis mode: no-llm (static only), standard (direct pipeline), agentic (LangGraph)",
    )
    parser.add_argument(
        "--output",
        help="Explicit analysis JSON path (legacy). Default: results/<repo>/latest/analysis.json",
    )
    parser.add_argument(
        "--results-dir",
        default="results",
        help="Root directory for per-repo results (default: results)",
    )
    parser.add_argument(
        "--run-id",
        help="Optional custom run identifier for results/<repo>/runs/<run_id>/",
    )
    parser.add_argument(
        "--legacy-output",
        action="store_true",
        help="With --output, use legacy outputs/ layout only (no per-repo results/)",
    )
    parser.add_argument(
        "--force-clone",
        action="store_true",
        help="Force re-clone when using --repo-url",
    )
    return parser.parse_args(argv)


def apply_mode_config(config: AnalyzerConfig, mode: str) -> AnalyzerConfig:
    """Return config with analysis mode set; preserve ENABLE_LLM from environment."""
    return replace(config, analysis_mode=mode)


def _disable_invalid_langsmith_tracing(config: AnalyzerConfig) -> None:
    """Prevent LangChain from tracing when LangSmith is not properly configured."""
    import os

    key = config.langsmith_api_key
    placeholders = {"your_langsmith_key_here", ""}
    if config.langsmith_tracing and (not key or key.strip() in placeholders):
        os.environ["LANGCHAIN_TRACING_V2"] = "false"
        os.environ.pop("LANGCHAIN_API_KEY", None)


def _build_command_examples(args: argparse.Namespace, repo_name: str) -> list[str]:
    repo_arg = f'--repo-path "{args.repo_path}"' if args.repo_path else f'--repo-url "{args.repo_url}"'
    return [
        f"poetry run python run_analysis.py {repo_arg} --mode {args.mode}",
        f"poetry run python tools/export_langgraph_visual.py --repo-name {repo_name}",
        f"poetry run python tools/generate_project_report.py --repo-name {repo_name}",
    ]


def _prepare_run_layout(
    args: argparse.Namespace,
    config: AnalyzerConfig,
) -> tuple[Path, object | None, str, str]:
    """Resolve repository, build per-repo paths, and return output metadata."""
    started_at = datetime.now(timezone.utc).isoformat()
    use_legacy = bool(args.legacy_output and args.output)
    use_results = not use_legacy

    resolved = resolve_repo_path(
        config,
        repo_path=args.repo_path,
        repo_url=args.repo_url,
        force_clone=args.force_clone,
    )
    repo_name = infer_repo_name(resolved_path=resolved, repo_url=args.repo_url)

    result_paths = None
    if use_results:
        explicit = Path(args.output) if args.output else None
        result_paths = setup_run_paths(
            results_dir=Path(args.results_dir),
            repo_name=repo_name,
            mode=args.mode,
            run_id=args.run_id,
            explicit_output=explicit,
            legacy_output=False,
        )
        output_path = result_paths.analysis_path
    else:
        output_path = Path(args.output) if args.output else config.default_output_path

    return output_path, result_paths, repo_name, started_at


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    if not args.repo_path and not args.repo_url:
        console.print("[red]Error:[/red] Provide --repo-path or --repo-url")
        return 1

    config = apply_mode_config(get_config(), args.mode)
    _disable_invalid_langsmith_tracing(config)

    try:
        output_path, result_paths, repo_name, started_at = _prepare_run_layout(args, config)
    except Exception as exc:
        console.print(f"[red]Analysis failed:[/red] {exc}")
        return 1

    command_examples = _build_command_examples(args, repo_name)

    console.print(f"[bold]Mode:[/bold] {args.mode}")
    console.print(f"[bold]Repo:[/bold] {repo_name}")
    console.print(f"[bold]Output:[/bold] {output_path}")
    if result_paths is not None:
        console.print(f"[bold]Latest:[/bold] {result_paths.latest_dir / 'analysis.json'}")

    try:
        if args.mode == "agentic":
            initial_state = create_initial_state(
                config,
                repo_path=args.repo_path,
                repo_url=args.repo_url,
                force_clone=args.force_clone,
                mode=args.mode,
                output_path=str(output_path),
                result_paths=serialize_paths(result_paths) if result_paths else None,
                run_started_at=started_at,
                command_examples=command_examples,
            )
            final_state = run_agentic_analysis(initial_state)
            validation_path = (
                result_paths.validation_path
                if result_paths
                else Path("outputs/validation_report.json")
            )
            console.print(f"[green]Analysis complete:[/green] {output_path}")
            console.print(f"[green]Validation report:[/green] {validation_path}")
            if final_state.get("errors"):
                console.print(
                    f"[yellow]Completed with {len(final_state['errors'])} warnings[/yellow]"
                )
        else:
            _, _, validation = run_direct_pipeline(
                config,
                repo_path=args.repo_path,
                repo_url=args.repo_url,
                force_clone=args.force_clone,
                mode=args.mode,
                output_path=output_path if result_paths is None else None,
                result_paths=result_paths,
                started_at=started_at,
                command_examples=command_examples,
            )
            validation_path = (
                result_paths.validation_path
                if result_paths
                else Path("outputs/validation_report.json")
            )
            console.print(f"[green]Analysis complete:[/green] {output_path}")
            console.print(
                f"[green]Validation:[/green] {validation.status} "
                f"(score {validation.overall_score}/100)"
            )
            console.print(f"[green]Validation report:[/green] {validation_path}")
    except Exception as exc:
        console.print(f"[red]Analysis failed:[/red] {exc}")
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
