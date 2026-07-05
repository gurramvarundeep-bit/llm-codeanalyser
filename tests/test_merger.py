"""Tests for merger output quality."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from analyzer.config import get_config
from analyzer.java_parser import parse_java_file
from analyzer.merger import build_project_analysis, extract_endpoints_from_classes

CONTROLLER_SOURCE = '''
package com.example.sakila.controller;

import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/actors")
public class ActorController {
    @GetMapping("/{actorId}")
    public ActorResponse getActor(Long actorId) {
        return service.find(actorId);
    }

    @Override
    public boolean equals(Object o) {
        return false;
    }
}
'''

ENUM_SOURCE = '''
package com.example.sakila.constant;

public enum Action {
    ACTION, NONE, CLASSICS;

    public String label() {
        return name();
    }
}
'''


def _parse_sources(tmp_path: Path) -> list[dict]:
    repo = tmp_path
    files = {
        "ActorController.java": CONTROLLER_SOURCE,
        "Action.java": ENUM_SOURCE,
    }
    parsed: list[dict] = []
    for name, source in files.items():
        path = tmp_path / name
        path.write_text(source, encoding="utf-8")
        parsed.extend(parse_java_file(path, repo))
    return parsed


def test_key_methods_exclude_boilerplate_and_enum_constants(tmp_path: Path) -> None:
    parsed = _parse_sources(tmp_path)
    config = get_config()
    endpoints = extract_endpoints_from_classes(parsed)

    analysis = build_project_analysis(
        project_name="spring-rest-sakila",
        repo_path=tmp_path,
        mode="no-llm",
        config=config,
        parsed_classes=parsed,
        endpoints=endpoints,
        chunks=[],
    )

    key_names = {m.method_name for m in analysis.key_methods}
    assert "equals" not in key_names
    assert "ACTION" not in key_names
    assert "NONE" not in key_names
    assert "getActor" in key_names


def test_static_fallback_summaries_in_no_llm_mode(tmp_path: Path) -> None:
    parsed = _parse_sources(tmp_path)
    config = get_config()
    endpoints = extract_endpoints_from_classes(parsed)

    analysis = build_project_analysis(
        project_name="spring-rest-sakila",
        repo_path=tmp_path,
        mode="no-llm",
        config=config,
        parsed_classes=parsed,
        endpoints=endpoints,
        chunks=[],
    )

    controller = next(c for c in analysis.classes if c.name == "ActorController")
    assert controller.summary
    assert "REST endpoints" in controller.summary

    get_method = next(m for m in analysis.key_methods if m.method_name == "getActor")
    assert get_method.summary == "Handles get actor operation."

    assert analysis.api_endpoints
    assert analysis.api_endpoints[0].summary == "Retrieves resource data."


def test_module_descriptions_are_populated(tmp_path: Path) -> None:
    parsed = _parse_sources(tmp_path)
    config = get_config()
    endpoints = extract_endpoints_from_classes(parsed)

    analysis = build_project_analysis(
        project_name="spring-rest-sakila",
        repo_path=tmp_path,
        mode="no-llm",
        config=config,
        parsed_classes=parsed,
        endpoints=endpoints,
        chunks=[],
    )

    assert analysis.modules
    for module in analysis.modules:
        assert module.description
        assert module.class_count > 0
        assert "Contains" in module.description

    controller_module = next(m for m in analysis.modules if m.name == "controller")
    assert "REST" in controller_module.description or "controller" in controller_module.description.lower()
    assert "ActorController" in controller_module.description


def test_complexity_summary_excludes_boilerplate(tmp_path: Path) -> None:
    parsed = _parse_sources(tmp_path)
    config = get_config()
    endpoints = extract_endpoints_from_classes(parsed)

    analysis = build_project_analysis(
        project_name="spring-rest-sakila",
        repo_path=tmp_path,
        mode="no-llm",
        config=config,
        parsed_classes=parsed,
        endpoints=endpoints,
        chunks=[],
    )

    highest = analysis.complexity_summary.highest_complexity_methods
    highest_names = {m.method_name for m in highest}
    assert "equals" not in highest_names
    assert "ACTION" not in highest_names
