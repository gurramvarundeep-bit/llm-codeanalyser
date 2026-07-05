"""Tests for per-repo result directory management."""

from __future__ import annotations

from pathlib import Path

from analyzer.result_manager import (
    build_run_id,
    infer_repo_name,
    sanitize_repo_name,
    setup_run_paths,
    sync_latest_artifacts,
)


def test_sanitize_repo_name_windows_safe() -> None:
    assert sanitize_repo_name("spring-rest-sakila") == "spring-rest-sakila"
    assert sanitize_repo_name("FluidVoice.git") == "FluidVoice"
    assert sanitize_repo_name('bad<>:"|?*name') == "bad-------name"
    assert sanitize_repo_name("  spaced name  ") == "spaced-name"


def test_infer_repo_name_from_path_and_url() -> None:
    assert infer_repo_name(resolved_path=Path("/tmp/spring-rest-sakila")) == "spring-rest-sakila"
    assert (
        infer_repo_name(repo_url="https://github.com/altic-dev/FluidVoice.git")
        == "FluidVoice"
    )


def test_setup_run_paths_creates_latest_and_run_dirs(tmp_path: Path) -> None:
    paths = setup_run_paths(
        results_dir=tmp_path / "results",
        repo_name="spring-rest-sakila",
        mode="no-llm",
        run_id="custom-run",
    )
    assert paths.repo_name == "spring-rest-sakila"
    assert paths.run_id == "custom-run"
    assert paths.run_dir.exists()
    assert paths.latest_dir.exists()
    assert paths.analysis_path == paths.run_dir / "analysis.json"
    assert paths.observability_path == paths.run_dir / "observability_report.json"
    assert paths.validation_path == paths.run_dir / "validation_report.json"
    assert paths.manifest_path == paths.run_dir / "run_manifest.json"
    assert paths.latest_dir == tmp_path / "results" / "spring-rest-sakila" / "latest"


def test_build_run_id_includes_mode() -> None:
    run_id = build_run_id("standard")
    assert run_id.endswith("_standard")


def test_sync_latest_artifacts_copies_run_files(tmp_path: Path) -> None:
    paths = setup_run_paths(
        results_dir=tmp_path,
        repo_name="demo",
        mode="no-llm",
        run_id="run-1",
    )
    paths.analysis_path.write_text('{"ok": true}', encoding="utf-8")
    paths.observability_path.write_text("{}", encoding="utf-8")
    sync_latest_artifacts(paths)
    assert (paths.latest_dir / "analysis.json").exists()
    assert (paths.latest_dir / "observability_report.json").exists()
