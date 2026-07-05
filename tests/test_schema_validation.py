"""Tests for Pydantic schema validation."""

from analyzer.schemas import ProjectAnalysis, build_empty_project_analysis, project_analysis_to_dict


def test_build_empty_project_analysis() -> None:
    analysis = build_empty_project_analysis("spring-rest-sakila")
    assert analysis.analysis_metadata.project_name == "spring-rest-sakila"
    assert analysis.classes == []
    assert analysis.api_endpoints == []


def test_serialize_project_analysis_to_json_dict() -> None:
    analysis = build_empty_project_analysis("demo")
    payload = project_analysis_to_dict(analysis)
    validated = ProjectAnalysis.model_validate(payload)
    assert validated.analysis_metadata.project_name == "demo"
    assert "analysis_metadata" in payload
    assert "project_overview" in payload
