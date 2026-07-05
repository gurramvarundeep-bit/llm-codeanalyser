"""Finalize analysis runs: validation, observability, manifest, and latest sync."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from analyzer.observability import ObservabilityTracker
from analyzer.result_manager import RunResultPaths, sync_latest_artifacts, write_run_manifest
from analyzer.schemas import ProjectAnalysis, ValidationReport
from analyzer.validation import validate_analysis, write_validation_report


def finalize_analysis_run(
    *,
    result_paths: RunResultPaths | None,
    project_analysis: ProjectAnalysis | dict[str, Any],
    tracker: ObservabilityTracker,
    repo_name: str,
    repo_path: str | None,
    repo_url: str | None,
    mode: str,
    started_at: str,
    legacy_observability_path: Path | None = None,
    command_examples: list[str] | None = None,
) -> ValidationReport:
    """Write observability, validation, manifest, and sync latest artifacts."""
    completed_at = datetime.now(timezone.utc).isoformat()

    if isinstance(project_analysis, ProjectAnalysis):
        analysis_model = project_analysis
    else:
        analysis_model = ProjectAnalysis.model_validate(project_analysis)

    validation = validate_analysis(
        analysis_model,
        repo_name=repo_name,
        mode=mode,
        observability=tracker,
    )

    obs_path = legacy_observability_path
    if result_paths is not None:
        obs_path = result_paths.observability_path
    if obs_path is None:
        obs_path = Path("outputs/observability_report.json")

    tracker.write_report(obs_path)
    write_validation_report(validation, validation_path_for(result_paths))

    if result_paths is not None:
        if result_paths.analysis_path != result_paths.run_dir / "analysis.json":
            run_copy = result_paths.run_dir / "analysis.json"
            if result_paths.analysis_path.exists():
                run_copy.write_text(
                    result_paths.analysis_path.read_text(encoding="utf-8"),
                    encoding="utf-8",
                )
        write_run_manifest(
            result_paths,
            repo_path=repo_path,
            repo_url=repo_url,
            mode=mode,
            started_at=started_at,
            completed_at=completed_at,
            command_examples=command_examples,
        )
        sync_latest_artifacts(result_paths)

    return validation


def validation_path_for(result_paths: RunResultPaths | None) -> Path:
    if result_paths is not None:
        return result_paths.validation_path
    return Path("outputs/validation_report.json")
