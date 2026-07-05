"""Token-aware chunking for LLM calls."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from analyzer.config import AnalyzerConfig
from analyzer.file_filter import file_to_relative_path

_LANGUAGE_MAP = {
    ".java": "java",
    ".py": "python",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".properties": "properties",
    ".gradle": "gradle",
    ".kts": "kotlin",
    ".toml": "toml",
    ".md": "markdown",
    ".js": "javascript",
}


def estimate_tokens(text: str, model: str = "gpt-4o-mini") -> int:
    """Estimate token count using tiktoken with a character-based fallback."""
    try:
        import tiktoken

        try:
            encoding = tiktoken.encoding_for_model(model)
        except KeyError:
            encoding = tiktoken.get_encoding("cl100k_base")
        return len(encoding.encode(text))
    except Exception:
        return max(1, len(text) // 4)


def create_chunks(
    files: list[Path],
    repo_root: Path,
    config: AnalyzerConfig,
) -> list[dict[str, Any]]:
    """Create token-aware chunks from discovered files."""
    chunks: list[dict[str, Any]] = []
    chunk_index = 0
    max_tokens = config.max_chunk_tokens

    for file_path in files:
        try:
            content = file_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue

        relative = file_to_relative_path(file_path, repo_root)
        language = _detect_language(file_path)
        token_count = estimate_tokens(content, config.openai_model)

        if token_count <= max_tokens:
            chunks.append(
                _build_chunk(chunk_index, relative, language, content, token_count)
            )
            chunk_index += 1
            continue

        # Split large files into smaller chunks by lines.
        lines = content.splitlines(keepends=True)
        current_lines: list[str] = []
        current_tokens = 0

        for line in lines:
            line_tokens = estimate_tokens(line, config.openai_model)
            if current_lines and current_tokens + line_tokens > max_tokens:
                chunk_text = "".join(current_lines)
                chunks.append(
                    _build_chunk(
                        chunk_index,
                        relative,
                        language,
                        chunk_text,
                        estimate_tokens(chunk_text, config.openai_model),
                    )
                )
                chunk_index += 1
                current_lines = []
                current_tokens = 0

            current_lines.append(line)
            current_tokens += line_tokens

        if current_lines:
            chunk_text = "".join(current_lines)
            chunks.append(
                _build_chunk(
                    chunk_index,
                    relative,
                    language,
                    chunk_text,
                    estimate_tokens(chunk_text, config.openai_model),
                )
            )
            chunk_index += 1

    return chunks


def _detect_language(file_path: Path) -> str:
    if file_path.name.endswith(".gradle.kts"):
        return "kotlin"
    return _LANGUAGE_MAP.get(file_path.suffix.lower(), "text")


def _build_chunk(
    chunk_id: int,
    file_path: str,
    language: str,
    content: str,
    token_count: int,
) -> dict[str, Any]:
    return {
        "chunk_id": f"chunk_{chunk_id:04d}",
        "file_path": file_path,
        "language": language,
        "token_count": token_count,
        "content": content,
    }
