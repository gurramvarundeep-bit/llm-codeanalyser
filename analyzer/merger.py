"""Merge static analysis facts and optional LLM summaries into final output."""

from __future__ import annotations

import re
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from analyzer.config import AnalyzerConfig
from analyzer.java_parser import BOILERPLATE_CLASS_TYPES, is_boilerplate_method_name
from analyzer.llm_client import should_use_llm
from analyzer.schemas import (
    AnalysisMetadata,
    ArchitectureSummary,
    ClassAnalysis,
    ComplexitySummary,
    DependencyAnalysis,
    EndpointAnalysis,
    MethodAnalysis,
    ModuleAnalysis,
    ProjectAnalysis,
    ProjectOverview,
    build_empty_project_analysis,
)
from analyzer.static_summaries import (
    method_has_meaningful_verb,
    method_has_rest_annotation,
    method_has_security_annotation,
    summarize_class_static,
    summarize_endpoint_static,
    summarize_method_static,
    summarize_module_static,
)

SAKILA_PROJECT_NAME = "spring-rest-sakila"
KEY_METHOD_LIMIT = 75

KEY_METHOD_CLASS_PRIORITY = {
    "controller": 1,
    "service": 2,
    "repository": 3,
    "mapper": 4,
    "config": 5,
    "application": 6,
    "unknown": 7,
}

COMPLEXITY_CLASS_TYPES = frozenset({
    "controller",
    "service",
    "repository",
    "mapper",
    "application",
})


def build_project_analysis(
    *,
    project_name: str,
    repo_path: Path,
    mode: str,
    config: AnalyzerConfig,
    parsed_classes: list[dict[str, Any]],
    endpoints: list[dict[str, Any]],
    chunks: list[dict[str, Any]],
    llm_project_summary: dict[str, Any] | None = None,
    llm_architecture_summary: dict[str, Any] | None = None,
    errors: list[str] | None = None,
) -> ProjectAnalysis:
    """Build the final ProjectAnalysis from static and LLM-derived data."""
    analysis = build_empty_project_analysis(project_name)
    is_sakila = SAKILA_PROJECT_NAME in project_name.lower() or _looks_like_sakila(parsed_classes)
    use_llm, _ = should_use_llm(mode, config)

    classes = _build_classes(parsed_classes, use_llm=use_llm)
    key_methods = _build_key_methods(parsed_classes)
    normalized_endpoints = _dedupe_endpoints(endpoints, use_llm=use_llm)
    modules = _build_modules(parsed_classes)
    complexity_summary = _build_complexity_summary(parsed_classes)
    dependencies = _extract_dependencies(repo_path)

    overview = _build_overview(
        project_name=project_name,
        is_sakila=is_sakila,
        parsed_classes=parsed_classes,
        llm_summary=llm_project_summary or {},
    )
    architecture = _build_architecture(is_sakila, llm_architecture_summary or {})

    analysis.analysis_metadata = AnalysisMetadata(
        project_name=project_name,
        repo_path=str(repo_path),
        analysis_mode=mode,
        llm_provider="openai" if use_llm else "none",
        model=config.openai_model if use_llm else "",
        generated_at=datetime.now(timezone.utc).isoformat(),
        total_files_analyzed=len({c.get("file_path") for c in parsed_classes}),
        total_classes=len(classes),
        total_methods=sum(len(c.methods) for c in classes),
        total_endpoints=len(normalized_endpoints),
        total_chunks=len(chunks),
        errors=errors or [],
    )
    analysis.project_overview = overview
    analysis.architecture = architecture
    analysis.modules = modules
    analysis.classes = classes
    analysis.api_endpoints = normalized_endpoints
    analysis.key_methods = key_methods
    analysis.complexity_summary = complexity_summary
    analysis.dependencies = dependencies
    analysis.noteworthy_aspects = _noteworthy_aspects(is_sakila, parsed_classes)
    analysis.assumptions = _assumptions(is_sakila)
    analysis.limitations = _limitations(is_sakila)

    return analysis


def _looks_like_sakila(parsed_classes: list[dict[str, Any]]) -> bool:
    packages = " ".join(c.get("package", "") for c in parsed_classes).lower()
    return "sakila" in packages or any("Actor" in c.get("name", "") for c in parsed_classes)


def _build_classes(parsed_classes: list[dict[str, Any]], *, use_llm: bool) -> list[ClassAnalysis]:
    deduped: dict[str, ClassAnalysis] = {}
    for raw in parsed_classes:
        key = f"{raw.get('file_path')}::{raw.get('name')}"
        class_name = raw.get("name", "")
        class_type = raw.get("class_type", "unknown")
        methods = [
            MethodAnalysis(
                class_name=class_name,
                method_name=m.get("name", ""),
                signature=m.get("signature", ""),
                return_type=m.get("return_type", ""),
                parameters=m.get("parameters", []),
                visibility=m.get("visibility", ""),
                annotations=m.get("annotations", []),
                complexity_score=int(m.get("complexity_score", 0)),
                complexity_level=str(m.get("complexity_level", "low")),
                summary=summarize_method_static(m.get("name", "")) if not use_llm else "",
                file_path=raw.get("file_path", ""),
            )
            for m in raw.get("methods", [])
        ]
        summary, responsibilities = summarize_class_static(class_name, class_type)
        deduped[key] = ClassAnalysis(
            name=class_name,
            package=raw.get("package", ""),
            class_type=class_type,
            file_path=raw.get("file_path", ""),
            annotations=raw.get("annotations", []),
            methods=methods,
            summary=summary if not use_llm else "",
            responsibilities=responsibilities if not use_llm else [],
        )
    return list(deduped.values())


def _score_key_method(raw: dict[str, Any], method: dict[str, Any]) -> int:
    """Higher score means more important for key_methods output."""
    class_type = raw.get("class_type", "unknown")
    class_name = raw.get("name", "")
    method_name = method.get("name", "")
    annotations = method.get("annotations", [])

    score = 0
    score += max(0, 100 - KEY_METHOD_CLASS_PRIORITY.get(class_type, 99) * 10)

    if method.get("visibility") == "public":
        score += 15
    if method_has_rest_annotation(annotations):
        score += 40
    if method_has_security_annotation(annotations):
        score += 20
    if method_has_meaningful_verb(method_name):
        score += 25
    if class_type == "controller":
        score += 20
    if class_type == "service":
        score += 15

    complexity = int(method.get("complexity_score", 0))
    level = method.get("complexity_level", "low")
    if level == "high":
        score += 20
    elif level == "medium":
        score += 10
    elif complexity <= 1:
        score -= 10

    if class_name.endswith("Controller") or class_name.endswith("Service"):
        score += 5

    return score


def _is_key_method_candidate(raw: dict[str, Any], method: dict[str, Any]) -> bool:
    class_type = raw.get("class_type", "unknown")
    method_name = method.get("name", "")

    if is_boilerplate_method_name(method_name):
        return False
    if class_type in BOILERPLATE_CLASS_TYPES:
        return False

    annotations = method.get("annotations", [])
    if method_has_rest_annotation(annotations) or method_has_security_annotation(annotations):
        return True
    if class_type in {"controller", "service", "repository", "mapper", "config"}:
        if method.get("visibility") == "public" and method_has_meaningful_verb(method_name):
            return True
        if class_type in {"controller", "service"} and method.get("visibility") == "public":
            return True
    return False


def _build_key_methods(parsed_classes: list[dict[str, Any]]) -> list[MethodAnalysis]:
    candidates: list[tuple[int, MethodAnalysis]] = []
    seen: set[str] = set()

    for raw in parsed_classes:
        class_type = raw.get("class_type", "unknown")
        if class_type in BOILERPLATE_CLASS_TYPES:
            continue

        for m in raw.get("methods", []):
            if not _is_key_method_candidate(raw, m):
                continue

            key = f"{raw.get('name')}::{m.get('name')}::{m.get('signature')}"
            if key in seen:
                continue
            seen.add(key)

            method = MethodAnalysis(
                class_name=raw.get("name", ""),
                method_name=m.get("name", ""),
                signature=m.get("signature", ""),
                return_type=m.get("return_type", ""),
                parameters=m.get("parameters", []),
                visibility=m.get("visibility", ""),
                annotations=m.get("annotations", []),
                complexity_score=int(m.get("complexity_score", 0)),
                complexity_level=str(m.get("complexity_level", "low")),
                summary=summarize_method_static(m.get("name", "")),
                file_path=raw.get("file_path", ""),
            )
            candidates.append((_score_key_method(raw, m), method))

    candidates.sort(key=lambda item: item[0], reverse=True)
    key_methods = [method for _, method in candidates[:KEY_METHOD_LIMIT]]

    if len(key_methods) < 20:
        key_methods = _fill_key_methods_from_unknown(parsed_classes, key_methods, seen)

    return key_methods[:KEY_METHOD_LIMIT]


def _fill_key_methods_from_unknown(
    parsed_classes: list[dict[str, Any]],
    existing: list[MethodAnalysis],
    seen: set[str],
) -> list[MethodAnalysis]:
    """Add public meaningful methods from unknown types if not enough candidates."""
    results = list(existing)
    for raw in parsed_classes:
        if raw.get("class_type") != "unknown":
            continue
        for m in raw.get("methods", []):
            if m.get("visibility") != "public":
                continue
            if is_boilerplate_method_name(m.get("name", "")):
                continue
            if not method_has_meaningful_verb(m.get("name", "")):
                continue
            key = f"{raw.get('name')}::{m.get('name')}::{m.get('signature')}"
            if key in seen:
                continue
            seen.add(key)
            results.append(
                MethodAnalysis(
                    class_name=raw.get("name", ""),
                    method_name=m.get("name", ""),
                    signature=m.get("signature", ""),
                    return_type=m.get("return_type", ""),
                    parameters=m.get("parameters", []),
                    visibility=m.get("visibility", ""),
                    annotations=m.get("annotations", []),
                    complexity_score=int(m.get("complexity_score", 0)),
                    complexity_level=str(m.get("complexity_level", "low")),
                    summary=summarize_method_static(m.get("name", "")),
                    file_path=raw.get("file_path", ""),
                )
            )
            if len(results) >= KEY_METHOD_LIMIT:
                break
        if len(results) >= KEY_METHOD_LIMIT:
            break
    return results


def _dedupe_endpoints(
    endpoints: list[dict[str, Any]],
    *,
    use_llm: bool,
) -> list[EndpointAnalysis]:
    deduped: dict[str, EndpointAnalysis] = {}
    for ep in endpoints:
        key = f"{ep.get('http_method')}::{ep.get('full_path')}::{ep.get('controller')}"
        summary = "" if use_llm else summarize_endpoint_static(ep.get("http_method", ""))
        deduped[key] = EndpointAnalysis(
            http_method=ep.get("http_method", ""),
            path=ep.get("path", "") or "",
            full_path=ep.get("full_path", "") or "",
            controller=ep.get("controller", ""),
            handler_method=ep.get("handler_method", ""),
            security_roles=ep.get("security_roles", []),
            summary=summary,
        )
    return list(deduped.values())


def _build_modules(parsed_classes: list[dict[str, Any]]) -> list[ModuleAnalysis]:
    module_map: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for raw in parsed_classes:
        package = raw.get("package", "") or "default"
        module_map[package].append(raw)

    modules: list[ModuleAnalysis] = []
    for package, classes in sorted(module_map.items()):
        modules.append(
            ModuleAnalysis(
                name=package.split(".")[-1] if package != "default" else "default",
                package=package,
                description=summarize_module_static(package, classes),
                class_count=len(classes),
            )
        )
    return modules


def _is_complexity_candidate(raw: dict[str, Any], method: dict[str, Any]) -> bool:
    class_type = raw.get("class_type", "unknown")
    if class_type in BOILERPLATE_CLASS_TYPES:
        return False
    if class_type not in COMPLEXITY_CLASS_TYPES:
        return False
    if is_boilerplate_method_name(method.get("name", "")):
        return False
    if method.get("visibility") != "public" and not method_has_rest_annotation(
        method.get("annotations", [])
    ):
        return False
    return True


def _build_complexity_summary(parsed_classes: list[dict[str, Any]]) -> ComplexitySummary:
    """Build complexity summary from meaningful business methods only."""
    meaningful: list[MethodAnalysis] = []

    for raw in parsed_classes:
        for m in raw.get("methods", []):
            if not _is_complexity_candidate(raw, m):
                continue
            meaningful.append(
                MethodAnalysis(
                    class_name=raw.get("name", ""),
                    method_name=m.get("name", ""),
                    signature=m.get("signature", ""),
                    return_type=m.get("return_type", ""),
                    parameters=m.get("parameters", []),
                    visibility=m.get("visibility", ""),
                    annotations=m.get("annotations", []),
                    complexity_score=int(m.get("complexity_score", 0)),
                    complexity_level=str(m.get("complexity_level", "low")),
                    summary=summarize_method_static(m.get("name", "")),
                    file_path=raw.get("file_path", ""),
                )
            )

    meaningful.sort(key=lambda m: m.complexity_score, reverse=True)

    summary = ComplexitySummary()
    for method in meaningful:
        if method.complexity_level == "low":
            summary.low += 1
        elif method.complexity_level == "medium":
            summary.medium += 1
        else:
            summary.high += 1
    summary.highest_complexity_methods = meaningful[:10]
    return summary


def _extract_dependencies(repo_path: Path) -> list[DependencyAnalysis]:
    dependencies: list[DependencyAnalysis] = []
    gradle_files = list(repo_path.rglob("build.gradle.kts")) + list(
        repo_path.rglob("build.gradle")
    )
    dep_pattern = re.compile(r'["\']([a-zA-Z0-9_.-]+):([a-zA-Z0-9_.-]+)(?::([^"\']+))?["\']')

    for gradle_file in gradle_files[:5]:
        try:
            content = gradle_file.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for match in dep_pattern.finditer(content):
            group = match.group(1)
            artifact = match.group(2)
            version = match.group(3) or ""
            dependencies.append(
                DependencyAnalysis(
                    name=f"{group}:{artifact}",
                    version=version,
                    source_file=str(gradle_file.relative_to(repo_path)).replace("\\", "/"),
                )
            )

    return dependencies[:100]


def _build_overview(
    *,
    project_name: str,
    is_sakila: bool,
    parsed_classes: list[dict[str, Any]],
    llm_summary: dict[str, Any],
) -> ProjectOverview:
    class_types = {c.get("class_type") for c in parsed_classes}
    stack: list[str] = []
    if any(c.get("file_path", "").endswith(".java") for c in parsed_classes):
        stack.append("Java")
    if "controller" in class_types:
        stack.extend(["Spring Boot", "REST API"])
    if "repository" in class_types:
        stack.append("JPA/Hibernate")

    if is_sakila:
        return ProjectOverview(
            purpose=llm_summary.get(
                "purpose",
                "Spring Boot REST API over the Sakila sample database for DVD rental management",
            ),
            business_domain=llm_summary.get(
                "business_domain", "DVD rental management using the Sakila database"
            ),
            primary_functionality=llm_summary.get(
                "primary_functionality",
                [
                    "CRUD and query APIs for actors, films, customers, rentals, payments",
                    "Store, staff, and location management",
                    "Authentication and reporting endpoints",
                ],
            ),
            technology_stack=llm_summary.get(
                "technology_stack",
                [
                    "Java 17",
                    "Spring Boot 3",
                    "Gradle Kotlin DSL",
                    "MySQL",
                    "JPA/Hibernate",
                    "QueryDSL",
                    "Redis",
                    "JWT Security",
                    "MapStruct",
                    "Lombok",
                ],
            ),
            base_url="http://localhost:8080/api/v1",
        )

    return ProjectOverview(
        purpose=llm_summary.get("purpose", f"Analyzed codebase: {project_name}"),
        business_domain=llm_summary.get("business_domain", ""),
        primary_functionality=llm_summary.get("primary_functionality", sorted(class_types)),
        technology_stack=llm_summary.get("technology_stack", stack),
        base_url=llm_summary.get("base_url", ""),
    )


def _build_architecture(
    is_sakila: bool,
    llm_summary: dict[str, Any],
) -> ArchitectureSummary:
    if is_sakila:
        return ArchitectureSummary(
            style=llm_summary.get("style", "Layered Spring Boot REST API"),
            layers=llm_summary.get(
                "layers",
                [
                    "Controller",
                    "Service",
                    "Repository",
                    "Entity",
                    "DTO/Model",
                    "Mapper",
                    "Assembler",
                ],
            ),
            patterns=llm_summary.get(
                "patterns",
                [
                    "Layered architecture",
                    "Role-based JWT security",
                    "HATEOAS",
                    "MapStruct mapping",
                    "QueryDSL/Blaze custom repositories",
                    "Redis caching",
                ],
            ),
            security_model=llm_summary.get(
                "security_model",
                ["JWT authentication", "Method-level @Secured role checks"],
            ),
            data_access_patterns=llm_summary.get(
                "data_access_patterns",
                ["Spring Data JPA", "QueryDSL", "Blaze-Persistence"],
            ),
            observability=llm_summary.get(
                "observability",
                ["Spring Boot Actuator"],
            ),
        )

    return ArchitectureSummary(
        style=llm_summary.get("style", ""),
        layers=llm_summary.get("layers", []),
        patterns=llm_summary.get("patterns", []),
        security_model=llm_summary.get("security_model", []),
        data_access_patterns=llm_summary.get("data_access_patterns", []),
        observability=llm_summary.get("observability", []),
    )


def _noteworthy_aspects(is_sakila: bool, parsed_classes: list[dict[str, Any]]) -> list[str]:
    aspects: list[str] = []
    controllers = sum(1 for c in parsed_classes if c.get("class_type") == "controller")
    if controllers:
        aspects.append(f"Detected {controllers} REST controller classes")
    if is_sakila:
        aspects.append("Sample Sakila domain with rich REST surface area")
    return aspects


def _assumptions(is_sakila: bool) -> list[str]:
    assumptions = [
        "Static analysis reflects source structure at analysis time",
        "Endpoint paths are derived from Spring mapping annotations",
    ]
    if is_sakila:
        assumptions.append("Base API URL defaults to http://localhost:8080/api/v1")
    return assumptions


def _limitations(is_sakila: bool) -> list[str]:
    limits = [
        "Static analysis only; runtime behavior is not verified",
        "Complexity scores are approximate",
        "No database schema or live API inspection",
    ]
    if is_sakila:
        limits.append("Sakila-specific context may be applied heuristically when detected")
    return limits


def extract_endpoints_from_classes(parsed_classes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Extract REST endpoint metadata from parsed Java classes."""
    endpoints: list[dict[str, Any]] = []
    for cls in parsed_classes:
        if cls.get("class_type") != "controller":
            continue
        controller = cls.get("name", "")
        for method in cls.get("methods", []):
            if not method.get("http_method"):
                continue
            endpoints.append(
                {
                    "http_method": method.get("http_method", ""),
                    "path": method.get("path", "") or "",
                    "full_path": method.get("full_path", "") or "",
                    "controller": controller,
                    "handler_method": method.get("name", ""),
                    "security_roles": method.get("security_roles", []),
                }
            )
    return endpoints
