from __future__ import annotations

import shutil
from pathlib import Path
from urllib.parse import urlparse

from git import Repo
from rich.console import Console

from analyzer.config import AnalyzerConfig


console = Console()


class RepoLoaderError(RuntimeError):
    """Raised when the repository cannot be loaded or validated."""


def resolve_repo_path(
    config: AnalyzerConfig,
    repo_path: str | None = None,
    repo_url: str | None = None,
    force_clone: bool = False,
) -> Path:
    """
    Resolve the repository location from either a local path or a GitHub URL.

    Priority:
    1. If repo_path is provided, validate and return it.
    2. If repo_url is provided, clone it into .local_repos/ and return that path.
    """

    if repo_path:
        return _resolve_local_repo(repo_path)

    if repo_url:
        return _clone_or_reuse_repo(
            config=config,
            repo_url=repo_url,
            force_clone=force_clone,
        )

    raise RepoLoaderError("Either repo_path or repo_url must be provided.")


def _resolve_local_repo(repo_path: str) -> Path:
    path = Path(repo_path).expanduser().resolve()

    if not path.exists():
        raise RepoLoaderError(f"Repository path does not exist: {path}")

    if not path.is_dir():
        raise RepoLoaderError(f"Repository path is not a directory: {path}")

    console.log(f"[green]Using local repository:[/green] {path}")
    return path


def _clone_or_reuse_repo(
    config: AnalyzerConfig,
    repo_url: str,
    force_clone: bool = False,
) -> Path:
    repo_name = _repo_name_from_url(repo_url)
    destination = config.local_repos_dir / repo_name

    if force_clone and destination.exists():
        console.log(f"[yellow]Removing existing cloned repo:[/yellow] {destination}")
        shutil.rmtree(destination)

    if destination.exists():
        console.log(f"[green]Using existing cloned repository:[/green] {destination}")
        return destination.resolve()

    config.local_repos_dir.mkdir(parents=True, exist_ok=True)

    console.log(f"[blue]Cloning repository:[/blue] {repo_url}")
    console.log(f"[blue]Destination:[/blue] {destination}")

    try:
        Repo.clone_from(repo_url, destination)
    except Exception as exc:
        raise RepoLoaderError(f"Failed to clone repository: {repo_url}") from exc

    return destination.resolve()


def _repo_name_from_url(repo_url: str) -> str:
    parsed = urlparse(repo_url)
    repo_name = Path(parsed.path).name

    if repo_name.endswith(".git"):
        repo_name = repo_name[:-4]

    if not repo_name:
        raise RepoLoaderError(f"Could not determine repository name from URL: {repo_url}")

    return repo_name