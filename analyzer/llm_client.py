"""Optional LangChain OpenAI client with static fallbacks."""

from __future__ import annotations

import json
import re
from typing import Any

from rich.console import Console
from tenacity import retry, stop_after_attempt, wait_exponential

from analyzer.config import AnalyzerConfig
from analyzer.prompts import (
    ARCHITECTURE_SUMMARY_PROMPT,
    CHUNK_KNOWLEDGE_PROMPT,
    PROJECT_OVERVIEW_PROMPT,
)

console = Console()


def _is_valid_api_key(key: str | None, placeholders: set[str] | None = None) -> bool:
    if not key or not key.strip():
        return False
    blocked = placeholders or {
        "your_openai_key_here",
        "your_langsmith_key_here",
    }
    return key.strip() not in blocked


def is_llm_available(config: AnalyzerConfig) -> bool:
    """Return True when LLM is enabled in config and an API key is present."""
    if not config.enable_llm:
        return False
    return _is_valid_api_key(config.openai_api_key)


def should_use_llm(mode: str, config: AnalyzerConfig) -> tuple[bool, str]:
    """
    Determine whether LLM calls should run for the given mode.

    Returns (use_llm, skip_reason).
    """
    if mode == "no-llm":
        return False, "mode is no-llm"
    if mode not in {"standard", "agentic"}:
        return False, f"unsupported mode: {mode}"
    if not config.enable_llm:
        return False, "ENABLE_LLM=false"
    if not _is_valid_api_key(config.openai_api_key):
        return False, "OPENAI_API_KEY is missing"
    return True, ""


def log_llm_skip_reason(mode: str, config: AnalyzerConfig) -> str | None:
    """Print a clear message when LLM enrichment is skipped; return the reason."""
    use_llm, reason = should_use_llm(mode, config)
    if not use_llm:
        console.print(f"[yellow]LLM enrichment skipped:[/yellow] {reason}")
        return reason
    return None


def prioritize_chunks_for_llm(
    chunks: list[dict[str, Any]],
    parsed_classes: list[dict[str, Any]],
    config: AnalyzerConfig,
) -> list[dict[str, Any]]:
    """Select the most important chunks for LLM enrichment."""
    controller_paths = {
        c.get("file_path", "")
        for c in parsed_classes
        if c.get("class_type") == "controller"
    }
    service_paths = {
        c.get("file_path", "")
        for c in parsed_classes
        if c.get("class_type") == "service"
    }

    def score_chunk(chunk: dict[str, Any]) -> int:
        path = chunk.get("file_path", "")
        lower = path.lower()
        score = 0
        if path in controller_paths:
            score += 100
        elif path in service_paths:
            score += 90
        elif "readme" in lower:
            score += 80
        elif lower.endswith("build.gradle.kts") or lower.endswith("build.gradle"):
            score += 70
        elif lower.endswith("application.yaml") or lower.endswith("application.yml"):
            score += 65
        elif "/controller/" in lower.replace("\\", "/"):
            score += 50
        elif "/service/" in lower.replace("\\", "/"):
            score += 40
        return score

    ranked = sorted(chunks, key=score_chunk, reverse=True)
    limit = config.max_llm_chunks
    return ranked[:limit]


def _configure_langsmith(config: AnalyzerConfig) -> None:
    if not config.langsmith_tracing:
        return
    if not _is_valid_api_key(config.langsmith_api_key):
        return

    import os

    os.environ.setdefault("LANGCHAIN_TRACING_V2", "true")
    os.environ.setdefault("LANGCHAIN_API_KEY", config.langsmith_api_key or "")
    os.environ.setdefault("LANGCHAIN_PROJECT", config.langsmith_project)


def _get_chat_model(config: AnalyzerConfig) -> Any:
    from langchain_openai import ChatOpenAI

    _configure_langsmith(config)
    return ChatOpenAI(
        model=config.openai_model,
        temperature=config.temperature,
        api_key=config.openai_api_key,
    )


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=8))
def _invoke_llm(config: AnalyzerConfig, prompt: str) -> str:
    model = _get_chat_model(config)
    response = model.invoke(prompt)
    content = getattr(response, "content", str(response))
    if isinstance(content, list):
        return "\n".join(str(part) for part in content)
    return str(content)


def _parse_json_response(text: str) -> dict[str, Any]:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass
    return {"raw_response": text}


def _static_chunk_summary(chunk: dict[str, Any]) -> dict[str, Any]:
    content = chunk.get("content", "")
    classes = re.findall(r"(?:class|interface)\s+(\w+)", content)
    methods = re.findall(r"(?:public|protected|private)\s+[\w<>,\s\[\]]+\s+(\w+)\s*\(", content)
    return {
        "classes": list(dict.fromkeys(classes))[:20],
        "methods": list(dict.fromkeys(methods))[:30],
        "endpoints": [],
        "notes": ["Static fallback summary (no LLM)"],
        "source": "static",
    }


def summarize_chunk(
    chunk: dict[str, Any],
    config: AnalyzerConfig,
    *,
    mode: str = "standard",
) -> dict[str, Any]:
    """Summarize a code chunk with LLM or static fallback."""
    use_llm, _ = should_use_llm(mode, config)
    if not use_llm:
        return _static_chunk_summary(chunk)

    prompt = CHUNK_KNOWLEDGE_PROMPT.format(
        file_path=chunk.get("file_path", ""),
        language=chunk.get("language", ""),
        content=chunk.get("content", "")[:8000],
    )

    try:
        text = _invoke_llm(config, prompt)
        result = _parse_json_response(text)
        result["source"] = "llm"
        return result
    except Exception as exc:
        fallback = _static_chunk_summary(chunk)
        fallback["error"] = str(exc)
        fallback["source"] = "static_fallback"
        return fallback


def summarize_architecture(
    static_context: str,
    config: AnalyzerConfig,
    *,
    mode: str = "standard",
) -> dict[str, Any]:
    """Summarize architecture with LLM or static fallback."""
    fallback = {
        "style": "Layered application architecture",
        "layers": [],
        "patterns": [],
        "security_model": [],
        "data_access_patterns": [],
        "observability": [],
        "noteworthy_aspects": ["Static analysis only"],
        "limitations": ["No LLM enrichment available"],
        "source": "static",
    }

    use_llm, _ = should_use_llm(mode, config)
    if not use_llm:
        return fallback

    prompt = ARCHITECTURE_SUMMARY_PROMPT.format(context=static_context[:12000])
    try:
        text = _invoke_llm(config, prompt)
        result = _parse_json_response(text)
        result["source"] = "llm"
        return result
    except Exception as exc:
        fallback["error"] = str(exc)
        fallback["source"] = "static_fallback"
        return fallback


def summarize_project(
    static_context: str,
    config: AnalyzerConfig,
    *,
    mode: str = "standard",
) -> dict[str, Any]:
    """Summarize project overview with LLM or static fallback."""
    fallback = {
        "purpose": "Application codebase analyzed via static extraction",
        "business_domain": "",
        "primary_functionality": [],
        "technology_stack": [],
        "source": "static",
    }

    use_llm, _ = should_use_llm(mode, config)
    if not use_llm:
        return fallback

    prompt = PROJECT_OVERVIEW_PROMPT.format(context=static_context[:12000])
    try:
        text = _invoke_llm(config, prompt)
        result = _parse_json_response(text)
        result["source"] = "llm"
        return result
    except Exception as exc:
        fallback["error"] = str(exc)
        fallback["source"] = "static_fallback"
        return fallback


def try_deep_agent_summarize(
    chunk: dict[str, Any],
    config: AnalyzerConfig,
    *,
    mode: str = "standard",
) -> dict[str, Any] | None:
    """Optional DeepAgents enrichment; returns None when disabled or unavailable."""
    if not config.enable_deep_agent:
        return None

    use_llm, _ = should_use_llm(mode, config)
    if not use_llm:
        return None

    try:
        import deepagents  # noqa: F401

        return summarize_chunk(chunk, config, mode=mode)
    except Exception:
        return None
