from __future__ import annotations

from pathlib import Path

from rich.console import Console

from analyzer.config import AnalyzerConfig


console = Console()


def is_allowed_file(file_path: Path, config: AnalyzerConfig) -> bool:
    """
    Return True if a file should be included in analysis.
    """

    if not file_path.is_file():
        return False

    if _is_inside_ignored_dir(file_path, config):
        return False

    if file_path.suffix.lower() in config.ignored_file_suffixes:
        return False

    if file_path.suffix.lower() in config.allowed_extensions:
        return True

    # Handles Gradle Kotlin DSL files like build.gradle.kts
    if file_path.name.endswith(".gradle.kts"):
        return True

    return False


def discover_files(repo_root: Path, config: AnalyzerConfig) -> list[Path]:
    """
    Walk the repository and return files relevant for codebase analysis.
    """

    repo_root = repo_root.resolve()
    discovered_files: list[Path] = []

    for file_path in repo_root.rglob("*"):
        if is_allowed_file(file_path, config):
            discovered_files.append(file_path.resolve())

    discovered_files.sort()

    console.log(
        f"[green]Discovered {len(discovered_files)} analyzable files[/green] "
        f"under {repo_root}"
    )

    return discovered_files


def file_to_relative_path(file_path: Path, repo_root: Path) -> str:
    """
    Convert an absolute file path into a repo-relative path.
    """

    return str(file_path.resolve().relative_to(repo_root.resolve())).replace("\\", "/")


def _is_inside_ignored_dir(file_path: Path, config: AnalyzerConfig) -> bool:
    """
    Check whether file is inside ignored directories like .git, build, target, etc.
    """

    path_parts = set(file_path.parts)
    return bool(path_parts.intersection(config.ignored_dirs))