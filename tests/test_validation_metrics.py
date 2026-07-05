"""Tests for validation scoring and quality metrics."""

from __future__ import annotations

from analyzer.observability import ObservabilityTracker
from analyzer.schemas import (
    AnalysisMetadata,
    ClassAnalysis,
    ComplexitySummary,
    EndpointAnalysis,
    MethodAnalysis,
    ProjectAnalysis,
    ProjectOverview,
    build_empty_project_analysis,
)
from analyzer.validation import NON_JAVA_PARSER_WARNING, validate_analysis


def _sakila_like_analysis() -> ProjectAnalysis:
    return ProjectAnalysis(
        analysis_metadata=AnalysisMetadata(
            project_name="spring-rest-sakila",
            analysis_mode="no-llm",
            total_files_analyzed=120,
            total_classes=10,
            total_methods=40,
            total_endpoints=5,
            total_chunks=20,
            errors=[],
        ),
        project_overview=ProjectOverview(
            purpose="Spring REST API for Sakila DVD rental database.",
            technology_stack=["Java", "Spring Boot"],
        ),
        classes=[
            ClassAnalysis(
                name="FilmController",
                class_type="controller",
                summary="REST controller for films.",
                methods=[
                    MethodAnalysis(
                        class_name="FilmController",
                        method_name="getFilms",
                        signature="getFilms()",
                        summary="Returns film list.",
                        complexity_level="low",
                    )
                ],
            )
        ],
        api_endpoints=[
            EndpointAnalysis(
                http_method="GET",
                path="/films",
                full_path="/api/v1/films",
                controller="FilmController",
                handler_method="getFilms",
                summary="List films.",
            )
        ],
        key_methods=[
            MethodAnalysis(
                class_name="FilmController",
                method_name="getFilms",
                signature="getFilms()",
                summary="Returns films.",
            )
        ],
        complexity_summary=ComplexitySummary(low=5, medium=2, high=1),
    )


def _tracker_with_coverage() -> ObservabilityTracker:
    tracker = ObservabilityTracker(mode="no-llm")
    tracker.set_metric("files_discovered", 120)
    tracker.set_metric("files_analyzed", 120)
    tracker.set_metric("classes_discovered", 10)
    tracker.set_metric("methods_discovered", 40)
    tracker.set_metric("endpoints_discovered", 5)
    tracker.set_metric("chunks_created", 20)
    tracker.start_stage("repo_intake")
    tracker.end_stage("repo_intake")
    return tracker


def test_valid_sakila_like_analysis_passes() -> None:
    report = validate_analysis(
        _sakila_like_analysis(),
        repo_name="spring-rest-sakila",
        mode="no-llm",
        observability=_tracker_with_coverage(),
    )
    assert report.status in {"pass", "warn"}
    assert report.overall_score >= 60
    assert report.quality_gates["json_schema_valid"] is True
    assert report.quality_gates["no_runtime_errors"] is True


def test_missing_summaries_reduce_score() -> None:
    analysis = _sakila_like_analysis()
    analysis.classes[0].summary = ""
    analysis.api_endpoints[0].summary = ""
    report = validate_analysis(
        analysis,
        repo_name="spring-rest-sakila",
        mode="no-llm",
        observability=_tracker_with_coverage(),
    )
    assert report.quality_metrics["empty_summary_count"] >= 2
    assert report.overall_score < 100


def test_duplicate_endpoints_detected() -> None:
    analysis = _sakila_like_analysis()
    duplicate = analysis.api_endpoints[0].model_copy()
    analysis.api_endpoints.append(duplicate)
    report = validate_analysis(
        analysis,
        repo_name="spring-rest-sakila",
        mode="no-llm",
        observability=_tracker_with_coverage(),
    )
    assert report.quality_metrics["duplicate_endpoint_count"] == 1
    assert any("Deduplicate" in item for item in report.improvement_opportunities)


def test_boilerplate_key_methods_detected() -> None:
    analysis = _sakila_like_analysis()
    analysis.key_methods.append(
        MethodAnalysis(
            class_name="Film",
            method_name="hashCode",
            signature="hashCode()",
            summary="hash code",
        )
    )
    report = validate_analysis(
        analysis,
        repo_name="spring-rest-sakila",
        mode="no-llm",
        observability=_tracker_with_coverage(),
    )
    assert report.quality_metrics["boilerplate_method_count"] >= 1


def test_non_java_empty_classes_produces_warning_not_hard_fail() -> None:
    analysis = build_empty_project_analysis("FluidVoice")
    tracker = ObservabilityTracker(mode="standard")
    tracker.set_metric("files_discovered", 50)
    tracker.set_metric("files_analyzed", 0)
    tracker.set_metric("chunks_created", 10)
    tracker.start_stage("file_discovery")
    tracker.end_stage("file_discovery")

    report = validate_analysis(
        analysis,
        repo_name="FluidVoice",
        mode="standard",
        observability=tracker,
    )
    assert NON_JAVA_PARSER_WARNING in report.warnings
    assert report.status in {"warn", "pass"}
    assert report.overall_score >= 40
