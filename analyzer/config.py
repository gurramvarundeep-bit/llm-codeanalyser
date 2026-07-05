from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv


load_dotenv(override=False)


@dataclass(frozen=True)
class AnalyzerConfig:
    """
    Central configuration for the codebase analyzer.

    This keeps file filtering, LLM settings, output paths, and observability
    settings in one place so the rest of the project stays clean.
    """

    # Project paths
    project_root: Path = field(default_factory=lambda: Path.cwd())
    local_repos_dir: Path = field(default_factory=lambda: Path.cwd() / ".local_repos")
    default_output_path: Path = field(
        default_factory=lambda: Path.cwd() / "outputs" / "spring_rest_sakila_analysis.json"
    )
    observability_output_path: Path = field(
        default_factory=lambda: Path.cwd() / "outputs" / "observability_report.json"
    )

    # File discovery settings
    allowed_extensions: set[str] = field(
        default_factory=lambda: {
            ".java",
            ".js",
            ".py",
            ".yaml",
            ".yml",
            ".properties",
            ".gradle",
            ".kts",
            ".toml",
            ".md",
        }
    )

    ignored_dirs: set[str] = field(
        default_factory=lambda: {
            ".git",
            ".gradle",
            ".venv",
            "build",
            "target",
            ".idea",
            ".vscode",
            "__pycache__",
            "node_modules",
        }
    )

    ignored_file_suffixes: set[str] = field(
        default_factory=lambda: {
            ".class",
            ".jar",
            ".war",
            ".zip",
            ".tar",
            ".gz",
            ".png",
            ".jpg",
            ".jpeg",
            ".gif",
            ".ico",
            ".pdf",
            
        }
    )

    # LLM settings
    openai_api_key: str | None = field(default_factory=lambda: os.getenv("OPENAI_API_KEY"))
    openai_model: str = field(default_factory=lambda: os.getenv("OPENAI_MODEL", "gpt-4o-mini"))
    temperature: float = field(default_factory=lambda: float(os.getenv("TEMPERATURE", "0")))
    max_chunk_tokens: int = field(default_factory=lambda: int(os.getenv("MAX_CHUNK_TOKENS", "5000")))
    max_llm_chunks: int = field(default_factory=lambda: int(os.getenv("MAX_LLM_CHUNKS", "20")))

    # Workflow settings
    analysis_mode: str = field(default_factory=lambda: os.getenv("ANALYSIS_MODE", "agentic"))
    enable_llm: bool = field(default_factory=lambda: _to_bool(os.getenv("ENABLE_LLM", "true")))
    enable_deep_agent: bool = field(
        default_factory=lambda: _to_bool(os.getenv("ENABLE_DEEP_AGENT", "false"))
    )
    enable_a2a_contracts: bool = field(
        default_factory=lambda: _to_bool(os.getenv("ENABLE_A2A_CONTRACTS", "true"))
    )

    # LangSmith observability
    langsmith_tracing: bool = field(
        default_factory=lambda: _to_bool(os.getenv("LANGSMITH_TRACING", "false"))
    )
    langsmith_api_key: str | None = field(default_factory=lambda: os.getenv("LANGSMITH_API_KEY"))
    langsmith_project: str = field(
        default_factory=lambda: os.getenv("LANGSMITH_PROJECT", "codebase-llm-analyzer")
    )


def _to_bool(value: str | None) -> bool:
    if value is None:
        return False

    return value.strip().lower() in {"1", "true", "yes", "y", "on"}


def get_config() -> AnalyzerConfig:
    """
    Factory function used by the application entry point and graph nodes.
    """

    config = AnalyzerConfig()
    config.local_repos_dir.mkdir(parents=True, exist_ok=True)
    config.default_output_path.parent.mkdir(parents=True, exist_ok=True)
    config.observability_output_path.parent.mkdir(parents=True, exist_ok=True)

    return config