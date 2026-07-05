"""Per-repository result directory management."""

from __future__ import annotations

import json
import re
import shutil
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse


@dataclass(frozen=True)
class RunResultPaths:
    """Filesystem paths for a single analysis run."""

    repo_name: str
    run_id: str
    results_root: Path
    repo_root: Path
    run_dir: Path
    latest_dir: Path
    analysis_path: Path
    observability_path: Path
    validation_path: Path
    manifest_path: Path
    graph_png_path: Path
    graph_mmd_path: Path
    graph_state_path: Path
    project_report_md_path: Path
    project_report_pdf_path: Path
    legacy_analysis_path: Path | None = None

    @property
    def uses_per_repo_layout(self) -> bool:
        return self.legacy_analysis_path is None


def sanitize_repo_name(name: str) -> str:
    """Return a Windows-safe folder name for a repository."""
    cleaned = name.strip().strip("/\\")
    if cleaned.endswith(".git"):
        cleaned = cleaned[:-4]
    cleaned = re.sub(r'[<>:"/\\|?*]', "-", cleaned)
    cleaned = re.sub(r"\s+", "-", cleaned)
    cleaned = cleaned.strip(". ")
    return cleaned or "unknown-repo"


def infer_repo_name(*, resolved_path: Path | None = None, repo_url: str | None = None) -> str:
    """Infer repository display name from local path or URL."""
    if resolved_path is not None:
        return sanitize_repo_name(resolved_path.name)
    if repo_url:
        parsed = urlparse(repo_url)
        name = Path(parsed.path).name
        return sanitize_repo_name(name)
    return "unknown-repo"


def build_run_id(mode: str, custom_run_id: str | None = None) -> str:
    """Build a timestamped run identifier."""
    if custom_run_id:
        return sanitize_repo_name(custom_run_id.replace(" ", "-"))
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    safe_mode = re.sub(r"[^a-zA-Z0-9_-]", "-", mode)
    return f"{timestamp}_{safe_mode}"


def setup_run_paths(
    *,
    results_dir: Path,
    repo_name: str,
    mode: str,
    run_id: str | None = None,
    explicit_output: Path | None = None,
    legacy_output: bool = False,
) -> RunResultPaths:
    """
    Create per-repo latest/ and timestamped runs/ directories.

    When explicit_output is set with legacy_output=True, only legacy path is used
    for analysis; per-repo paths are still returned for optional artifacts.
    """
    safe_repo = sanitize_repo_name(repo_name)
    resolved_run_id = build_run_id(mode, run_id)

    repo_root = results_dir / safe_repo
    latest_dir = repo_root / "latest"
    run_dir = repo_root / "runs" / resolved_run_id

    latest_dir.mkdir(parents=True, exist_ok=True)
    run_dir.mkdir(parents=True, exist_ok=True)

    analysis_path = run_dir / "analysis.json"
    if explicit_output is not None and legacy_output:
        analysis_path = explicit_output.expanduser().resolve()
        analysis_path.parent.mkdir(parents=True, exist_ok=True)
    elif explicit_output is not None:
        analysis_path = explicit_output.expanduser().resolve()
        analysis_path.parent.mkdir(parents=True, exist_ok=True)

    paths = RunResultPaths(
        repo_name=safe_repo,
        run_id=resolved_run_id,
        results_root=results_dir,
        repo_root=repo_root,
        run_dir=run_dir,
        latest_dir=latest_dir,
        analysis_path=analysis_path,
        observability_path=run_dir / "observability_report.json",
        validation_path=run_dir / "validation_report.json",
        manifest_path=run_dir / "run_manifest.json",
        graph_png_path=latest_dir / "langgraph_workflow.png",
        graph_mmd_path=latest_dir / "langgraph_workflow.mmd",
        graph_state_path=latest_dir / "langgraph_initial_state.json",
        project_report_md_path=latest_dir / "project_report.md",
        project_report_pdf_path=latest_dir / "project_report.pdf",
        legacy_analysis_path=explicit_output if legacy_output else None,
    )
    return paths


def copy_to_latest(paths: RunResultPaths, filenames: list[str]) -> None:
    """Copy named artifacts from run_dir to latest_dir."""
    paths.latest_dir.mkdir(parents=True, exist_ok=True)
    for name in filenames:
        source = paths.run_dir / name
        if not source.exists():
            continue
        shutil.copy2(source, paths.latest_dir / name)


def sync_latest_artifacts(paths: RunResultPaths) -> None:
    """Copy standard run artifacts into the repo latest/ folder."""
    copy_to_latest(
        paths,
        [
            "analysis.json",
            "observability_report.json",
            "validation_report.json",
            "run_manifest.json",
        ],
    )
    if paths.analysis_path.exists() and paths.analysis_path != paths.latest_dir / "analysis.json":
        shutil.copy2(paths.analysis_path, paths.latest_dir / "analysis.json")


def serialize_paths(paths: RunResultPaths) -> dict[str, str]:
    """Serialize RunResultPaths for LangGraph state."""
    return {
        "repo_name": paths.repo_name,
        "run_id": paths.run_id,
        "results_root": str(paths.results_root),
        "repo_root": str(paths.repo_root),
        "run_dir": str(paths.run_dir),
        "latest_dir": str(paths.latest_dir),
        "analysis_path": str(paths.analysis_path),
        "observability_path": str(paths.observability_path),
        "validation_path": str(paths.validation_path),
        "manifest_path": str(paths.manifest_path),
        "graph_png_path": str(paths.graph_png_path),
        "graph_mmd_path": str(paths.graph_mmd_path),
        "graph_state_path": str(paths.graph_state_path),
        "project_report_md_path": str(paths.project_report_md_path),
        "project_report_pdf_path": str(paths.project_report_pdf_path),
        "legacy_analysis_path": str(paths.legacy_analysis_path)
        if paths.legacy_analysis_path
        else "",
    }


def deserialize_paths(data: dict[str, str] | None) -> RunResultPaths | None:
    """Restore RunResultPaths from LangGraph state."""
    if not data:
        return None
    legacy = data.get("legacy_analysis_path") or None
    return RunResultPaths(
        repo_name=data["repo_name"],
        run_id=data["run_id"],
        results_root=Path(data["results_root"]),
        repo_root=Path(data["repo_root"]),
        run_dir=Path(data["run_dir"]),
        latest_dir=Path(data["latest_dir"]),
        analysis_path=Path(data["analysis_path"]),
        observability_path=Path(data["observability_path"]),
        validation_path=Path(data["validation_path"]),
        manifest_path=Path(data["manifest_path"]),
        graph_png_path=Path(data["graph_png_path"]),
        graph_mmd_path=Path(data["graph_mmd_path"]),
        graph_state_path=Path(data["graph_state_path"]),
        project_report_md_path=Path(data["project_report_md_path"]),
        project_report_pdf_path=Path(data["project_report_pdf_path"]),
        legacy_analysis_path=Path(legacy) if legacy else None,
    )


def write_run_manifest(
    paths: RunResultPaths,
    *,
    repo_path: str | None,
    repo_url: str | None,
    mode: str,
    started_at: str,
    completed_at: str,
    command_examples: list[str] | None = None,
) -> Path:
    """Write run_manifest.json for the current run."""
    manifest = {
        "repo_name": paths.repo_name,
        "repo_path": repo_path or "",
        "repo_url": repo_url or "",
        "mode": mode,
        "run_id": paths.run_id,
        "started_at": started_at,
        "completed_at": completed_at,
        "analysis_output": str(paths.analysis_path),
        "observability_output": str(paths.observability_path),
        "validation_output": str(paths.validation_path),
        "graph_output": str(paths.graph_png_path),
        "report_output": str(paths.project_report_pdf_path),
        "command_examples": command_examples or [],
    }
    paths.manifest_path.parent.mkdir(parents=True, exist_ok=True)
    paths.manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return paths.manifest_path
