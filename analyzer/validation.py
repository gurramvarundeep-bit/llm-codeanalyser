"""Analysis quality validation, scoring, and validation report generation."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from analyzer.observability import ObservabilityTracker
from analyzer.schemas import (
    ProjectAnalysis,
    ValidationReport,
    build_empty_project_analysis,
)

BOILERPLATE_METHOD_NAMES = frozenset(
    {
        "equals",
        "hashCode",
        "toString",
        "builder",
        "canEqual",
        "valueOf",
        "values",
        "name",
        "ordinal",
        "clone",
        "finalize",
        "wait",
        "notify",
        "notifyAll",
    }
)

NON_JAVA_PARSER_WARNING = (
    "Static extraction is optimized for Java/Spring; this repo appears to "
    "require additional language-specific parser support."
)


def _is_nonempty(value: str | None) -> bool:
    return bool(value and value.strip())


def _detect_java_spring_repo(
    analysis: ProjectAnalysis,
    observability: dict[str, Any] | ObservabilityTracker | None,
) -> bool:
    """Heuristic: repo is expected to yield Java/Spring static facts."""
    meta = analysis.analysis_metadata
    if meta.total_classes > 0 or meta.total_endpoints > 0:
        return True

    stack = " ".join(analysis.project_overview.technology_stack).lower()
    if "java" in stack or "spring" in stack:
        return True

    metrics: dict[str, Any] = {}
    if isinstance(observability, ObservabilityTracker):
        metrics = observability.metrics
    elif isinstance(observability, dict):
        metrics = observability.get("metrics", {})

    files_analyzed = int(metrics.get("files_analyzed", meta.total_files_analyzed) or 0)
    if files_analyzed > 0:
        return True

    for dep in analysis.dependencies:
        source = dep.source_file.lower()
        if source.endswith(".java") or "gradle" in source or "pom.xml" in source:
            return True

    return False


def _endpoint_key(endpoint: dict[str, Any]) -> tuple[str, str, str]:
    return (
        str(endpoint.get("http_method", "")).upper(),
        str(endpoint.get("full_path", "")),
        str(endpoint.get("controller", "")),
    )


def _method_key(method: dict[str, Any]) -> tuple[str, str, str]:
    return (
        str(method.get("class_name", "")),
        str(method.get("method_name", "")),
        str(method.get("signature", "")),
    )


def _count_duplicates(keys: list[tuple[str, ...]]) -> int:
    seen: set[tuple[str, ...]] = set()
    duplicates = 0
    for key in keys:
        if key in seen:
            duplicates += 1
        else:
            seen.add(key)
    return duplicates


def _class_type_distribution(classes: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for cls in classes:
        class_type = str(cls.get("class_type", "unknown") or "unknown").lower()
        counts[class_type] = counts.get(class_type, 0) + 1
    return counts


def _endpoint_path_issues(endpoints: list[dict[str, Any]]) -> tuple[int, list[str]]:
    invalid = 0
    warnings: list[str] = []
    for ep in endpoints:
        full_path = str(ep.get("full_path", ""))
        http_method = str(ep.get("http_method", ""))
        if not http_method:
            continue
        if not full_path:
            invalid += 1
            continue
        if not full_path.startswith("/"):
            invalid += 1
            warnings.append(f"Endpoint path does not start with '/': {http_method} {full_path}")
        if "//" in full_path:
            invalid += 1
            warnings.append(f"Endpoint path contains double slashes: {http_method} {full_path}")
    return invalid, warnings


def _observability_dict(tracker: ObservabilityTracker | dict[str, Any] | None) -> dict[str, Any]:
    if tracker is None:
        return {}
    if isinstance(tracker, ObservabilityTracker):
        return tracker.to_dict()
    return tracker


def validate_analysis(
    project_analysis: ProjectAnalysis | dict[str, Any],
    *,
    repo_name: str,
    mode: str,
    observability: ObservabilityTracker | dict[str, Any] | None = None,
) -> ValidationReport:
    """Build a validation report with quality gates, metrics, and scoring."""
    errors: list[str] = []
    warnings: list[str] = []
    improvement_opportunities: list[str] = []

    schema_valid = True
    validated: ProjectAnalysis
    try:
        if isinstance(project_analysis, ProjectAnalysis):
            validated = project_analysis
        else:
            validated = ProjectAnalysis.model_validate(project_analysis)
    except Exception as exc:
        schema_valid = False
        errors.append(f"JSON schema validation failed: {exc}")
        validated = build_empty_project_analysis(repo_name)
        validated.analysis_metadata.errors.append(str(exc))

    payload = validated.model_dump(mode="json")
    meta = validated.analysis_metadata
    obs = _observability_dict(observability)
    metrics = obs.get("metrics", {})

    files_discovered = int(metrics.get("files_discovered", 0) or 0)
    files_analyzed = int(metrics.get("files_analyzed", meta.total_files_analyzed) or 0)
    classes_discovered = int(metrics.get("classes_discovered", meta.total_classes) or 0)
    methods_discovered = int(metrics.get("methods_discovered", meta.total_methods) or 0)
    endpoints_discovered = int(metrics.get("endpoints_discovered", meta.total_endpoints) or 0)
    chunks_created = int(metrics.get("chunks_created", meta.total_chunks) or 0)
    estimated_tokens = int(metrics.get("estimated_tokens", 0) or 0)
    llm_chunks_selected = int(metrics.get("llm_chunks_selected", 0) or 0)

    classes = payload.get("classes", [])
    endpoints = payload.get("api_endpoints", [])
    key_methods = payload.get("key_methods", [])

    java_spring_repo = _detect_java_spring_repo(validated, observability)

    empty_class_summaries = sum(1 for c in classes if not _is_nonempty(c.get("summary")))
    empty_method_summaries = sum(
        1
        for c in classes
        for m in c.get("methods", [])
        if not _is_nonempty(m.get("summary"))
    )
    empty_endpoint_summaries = sum(1 for e in endpoints if not _is_nonempty(e.get("summary")))
    empty_summary_count = empty_class_summaries + empty_method_summaries + empty_endpoint_summaries

    total_classes = len(classes)
    total_endpoints = len(endpoints)
    total_key_methods = len(key_methods)

    classes_with_summaries = total_classes - empty_class_summaries
    methods_in_classes = sum(len(c.get("methods", [])) for c in classes)
    methods_with_summaries = methods_in_classes - empty_method_summaries
    endpoints_with_summaries = total_endpoints - empty_endpoint_summaries

    classes_with_summaries_pct = (
        round(100.0 * classes_with_summaries / total_classes, 2) if total_classes else 0.0
    )
    methods_with_summaries_pct = (
        round(100.0 * methods_with_summaries / methods_in_classes, 2)
        if methods_in_classes
        else 0.0
    )
    endpoints_with_summaries_pct = (
        round(100.0 * endpoints_with_summaries / total_endpoints, 2)
        if total_endpoints
        else 0.0
    )

    endpoint_keys = [_endpoint_key(e) for e in endpoints if e.get("http_method")]
    duplicate_endpoint_count = _count_duplicates(endpoint_keys)

    method_keys = [_method_key(m) for m in key_methods if m.get("method_name")]
    duplicate_method_count = _count_duplicates(method_keys)

    boilerplate_method_count = sum(
        1 for m in key_methods if str(m.get("method_name", "")) in BOILERPLATE_METHOD_NAMES
    )

    invalid_endpoint_count, endpoint_warnings = _endpoint_path_issues(endpoints)
    warnings.extend(endpoint_warnings[:10])

    mapped_endpoints = [e for e in endpoints if e.get("http_method")]
    valid_paths = sum(
        1
        for e in mapped_endpoints
        if _is_nonempty(e.get("full_path"))
        and str(e.get("full_path", "")).startswith("/")
        and "//" not in str(e.get("full_path", ""))
    )
    endpoint_path_completeness_pct = (
        round(100.0 * valid_paths / len(mapped_endpoints), 2) if mapped_endpoints else 100.0
    )

    key_method_quality_pct = 100.0
    if total_key_methods:
        quality_methods = total_key_methods - duplicate_method_count - boilerplate_method_count
        key_method_quality_pct = round(max(0.0, 100.0 * quality_methods / total_key_methods), 2)

    complexity = payload.get("complexity_summary", {})
    low = int(complexity.get("low", 0) or 0)
    medium = int(complexity.get("medium", 0) or 0)
    high = int(complexity.get("high", 0) or 0)
    total_complexity = low + medium + high
    high_complexity_pct = round(100.0 * high / total_complexity, 2) if total_complexity else 0.0
    highest_complexity_methods = complexity.get("highest_complexity_methods", [])[:5]

    llm_enabled = meta.llm_provider not in {"", "none"}
    llm_calls = int(metrics.get("llm_calls", 0) or 0)
    llm_failures = int(metrics.get("llm_failures", 0) or 0)
    llm_skipped_reason = str(metrics.get("llm_skipped_reason", "") or "")
    llm_failure_rate = round(100.0 * llm_failures / llm_calls, 2) if llm_calls else 0.0
    llm_coverage_pct = (
        round(100.0 * llm_chunks_selected / chunks_created, 2) if chunks_created else 0.0
    )

    file_coverage_pct = (
        round(100.0 * files_analyzed / files_discovered, 2) if files_discovered else 0.0
    )

    has_project_overview = _is_nonempty(validated.project_overview.purpose) or bool(
        validated.project_overview.primary_functionality
    )
    has_classes = total_classes > 0
    has_key_methods = total_key_methods > 0
    has_endpoints = total_endpoints > 0
    has_complexity = total_complexity > 0
    has_observability = bool(obs.get("stage_durations")) and bool(metrics)
    no_runtime_errors = len(meta.errors) == 0

    quality_gates = {
        "json_schema_valid": schema_valid,
        "analysis_has_project_overview": has_project_overview,
        "analysis_has_classes": has_classes,
        "analysis_has_key_methods": has_key_methods,
        "analysis_has_endpoints": has_endpoints,
        "analysis_has_complexity_summary": has_complexity,
        "analysis_has_observability": has_observability,
        "no_runtime_errors": no_runtime_errors,
    }

    if not java_spring_repo and files_discovered > 0 and not has_classes and not has_endpoints:
        warnings.append(NON_JAVA_PARSER_WARNING)
        improvement_opportunities.append(
            "Add language-specific parsers (e.g., Python AST, TypeScript) to improve coverage."
        )

    if duplicate_endpoint_count:
        improvement_opportunities.append(
            f"Deduplicate {duplicate_endpoint_count} repeated REST endpoint mapping(s)."
        )
    if duplicate_method_count:
        improvement_opportunities.append(
            f"Review {duplicate_method_count} duplicate key method entr(y/ies)."
        )
    if boilerplate_method_count:
        improvement_opportunities.append(
            f"Filter {boilerplate_method_count} boilerplate method(s) from key_methods."
        )
    if empty_summary_count > 0:
        improvement_opportunities.append(
            f"Fill {empty_summary_count} empty summar(y/ies) via static templates or LLM enrichment."
        )
    if invalid_endpoint_count:
        improvement_opportunities.append(
            f"Fix {invalid_endpoint_count} endpoint path(s) missing leading slash or containing '//'."
        )
    if high_complexity_pct > 25:
        improvement_opportunities.append(
            "Review high-complexity methods for refactoring candidates."
        )
    if llm_enabled and llm_failures:
        improvement_opportunities.append(
            f"Investigate {llm_failures} LLM failure(s); verify API key, model, and chunk limits."
        )
    if java_spring_repo and file_coverage_pct < 50 and files_discovered > 0:
        improvement_opportunities.append(
            "Low Java file analysis coverage — verify file filters and parser scope."
        )

    score = 100.0
    if not schema_valid:
        score -= 50
    if not no_runtime_errors:
        score -= min(30, 10 * len(meta.errors))
    if java_spring_repo and not has_project_overview:
        score -= 10
    if java_spring_repo and not has_classes:
        score -= 15
    if java_spring_repo and not has_endpoints:
        score -= 15
    if duplicate_endpoint_count:
        score -= min(15, 3 * duplicate_endpoint_count)
    if duplicate_method_count:
        score -= min(10, 2 * duplicate_method_count)
    if empty_summary_count:
        score -= min(15, empty_summary_count)
    if boilerplate_method_count:
        score -= min(10, 2 * boilerplate_method_count)
    if invalid_endpoint_count:
        score -= min(10, 2 * invalid_endpoint_count)
    if llm_enabled and llm_failures:
        score -= min(15, 5 * llm_failures)
    if java_spring_repo and files_discovered > 0 and file_coverage_pct < 50:
        score -= 10
    if not has_observability:
        score -= 5

    overall_score = int(max(0, min(100, round(score))))

    critical_failure = not schema_valid or (not no_runtime_errors and len(meta.errors) >= 3)
    if critical_failure or overall_score < 60:
        status = "fail"
    elif overall_score < 85 or warnings or not java_spring_repo:
        status = "warn"
    else:
        status = "pass"

    if overall_score >= 85 and warnings and status == "warn":
        pass  # keep warn for non-critical limitations

    summary_parts = [
        f"Validation score {overall_score}/100 ({status}).",
        f"Analyzed {files_analyzed} of {files_discovered} discovered files.",
    ]
    if java_spring_repo:
        summary_parts.append(
            f"Extracted {total_classes} classes, {total_key_methods} key methods, "
            f"{total_endpoints} endpoints."
        )
    else:
        summary_parts.append("Non-Java repository detected; static parser coverage is limited.")
    if improvement_opportunities:
        summary_parts.append(f"{len(improvement_opportunities)} improvement opportunity(ies) noted.")

    class_type_distribution = _class_type_distribution(classes)

    return ValidationReport(
        repo_name=repo_name,
        analysis_mode=mode,
        overall_score=overall_score,
        status=status,  # type: ignore[arg-type]
        summary=" ".join(summary_parts),
        quality_gates=quality_gates,
        coverage_metrics={
            "files_discovered": files_discovered,
            "files_analyzed": files_analyzed,
            "file_analysis_coverage_percent": file_coverage_pct,
            "classes_discovered": classes_discovered,
            "methods_discovered": methods_discovered,
            "endpoints_discovered": endpoints_discovered,
            "chunks_created": chunks_created,
            "estimated_tokens": estimated_tokens,
            "llm_chunks_selected": llm_chunks_selected,
            "llm_coverage_percent": llm_coverage_pct,
        },
        quality_metrics={
            "classes_with_summaries_percent": classes_with_summaries_pct,
            "methods_with_summaries_percent": methods_with_summaries_pct,
            "endpoints_with_summaries_percent": endpoints_with_summaries_pct,
            "endpoint_path_completeness_percent": endpoint_path_completeness_pct,
            "key_method_quality_percent": key_method_quality_pct,
            "duplicate_endpoint_count": duplicate_endpoint_count,
            "duplicate_method_count": duplicate_method_count,
            "empty_summary_count": empty_summary_count,
            "invalid_endpoint_count": invalid_endpoint_count,
            "boilerplate_method_count": boilerplate_method_count,
            "class_type_distribution": class_type_distribution,
        },
        complexity_metrics={
            "low": low,
            "medium": medium,
            "high": high,
            "high_complexity_percent": high_complexity_pct,
            "highest_complexity_methods": highest_complexity_methods,
        },
        llm_metrics={
            "llm_enabled": llm_enabled,
            "llm_provider": meta.llm_provider or "none",
            "llm_calls": llm_calls,
            "llm_failures": llm_failures,
            "llm_failure_rate_percent": llm_failure_rate,
            "llm_skipped_reason": llm_skipped_reason,
        },
        improvement_opportunities=improvement_opportunities,
        warnings=warnings,
        errors=errors + list(meta.errors),
    )


def write_validation_report(report: ValidationReport, path: Path) -> Path:
    """Persist validation report JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(report.model_dump(mode="json"), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return path
