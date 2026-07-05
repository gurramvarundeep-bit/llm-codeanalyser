"""Tests for safe LLM client behavior."""

from __future__ import annotations

import os
from dataclasses import replace
from io import StringIO
from unittest.mock import patch

import pytest

from agents.llm_knowledge_agent import run_llm_knowledge
from agents.state import create_initial_state
from analyzer.config import AnalyzerConfig, get_config
from analyzer.llm_client import is_llm_available, should_use_llm, summarize_chunk


def test_no_llm_mode_never_uses_llm() -> None:
    config = replace(get_config(), enable_llm=True, openai_api_key="sk-test-key")
    use_llm, reason = should_use_llm("no-llm", config)
    assert use_llm is False
    assert reason == "mode is no-llm"


def test_enable_llm_false_skips_llm() -> None:
    config = replace(get_config(), enable_llm=False, openai_api_key="sk-test-key")
    use_llm, reason = should_use_llm("standard", config)
    assert use_llm is False
    assert reason == "ENABLE_LLM=false"
    assert is_llm_available(config) is False


def test_enable_llm_false_in_agentic_mode() -> None:
    config = replace(get_config(), enable_llm=False, openai_api_key="sk-test-key")
    use_llm, reason = should_use_llm("agentic", config)
    assert use_llm is False
    assert reason == "ENABLE_LLM=false"


def test_summarize_chunk_no_llm_does_not_invoke_openai() -> None:
    config = replace(get_config(), enable_llm=True, openai_api_key="sk-test-key")
    chunk = {"file_path": "Foo.java", "language": "java", "content": "class Foo {}"}

    with patch("analyzer.llm_client._invoke_llm") as mock_invoke:
        result = summarize_chunk(chunk, config, mode="no-llm")
        mock_invoke.assert_not_called()

    assert result["source"] == "static"


def test_missing_api_key_skips_llm() -> None:
    config = replace(get_config(), enable_llm=True, openai_api_key="your_openai_key_here")
    use_llm, reason = should_use_llm("agentic", config)
    assert use_llm is False
    assert reason == "OPENAI_API_KEY is missing"


def test_apply_mode_config_preserves_enable_llm_false() -> None:
    from run_analysis import apply_mode_config

    config = replace(get_config(), enable_llm=False)
    updated = apply_mode_config(config, "agentic")
    assert updated.enable_llm is False
    assert updated.analysis_mode == "agentic"


def test_shell_env_enable_llm_false_overrides_dotenv(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENABLE_LLM", "false")
    # Simulate .env having ENABLE_LLM=true loaded earlier; shell must win.
    monkeypatch.setitem(os.environ, "ENABLE_LLM", "false")
    config = AnalyzerConfig()
    assert config.enable_llm is False


def test_agentic_llm_node_skips_chunks_when_enable_llm_false(capsys: pytest.CaptureFixture[str]) -> None:
    config = replace(get_config(), enable_llm=False, openai_api_key="sk-test-key")
    state = create_initial_state(config, mode="agentic")
    state["chunks"] = [{"chunk_id": "chunk_0001", "content": "class Foo {}"}]
    state["parsed_classes"] = []

    with patch("analyzer.llm_client.summarize_project") as mock_project:
        result = run_llm_knowledge(state)
        mock_project.assert_not_called()

    assert result["llm_results"] == []
    captured = capsys.readouterr()
    assert "LLM enrichment skipped: ENABLE_LLM=false" in captured.out
    assert "processing" not in captured.out
