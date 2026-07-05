"""Static fallback summaries for no-llm mode."""

from __future__ import annotations

import re

MEANINGFUL_VERBS = (
    "get",
    "find",
    "search",
    "create",
    "add",
    "update",
    "delete",
    "return",
    "login",
    "authenticate",
    "report",
    "map",
    "save",
    "remove",
    "list",
    "fetch",
    "register",
    "rent",
    "pay",
)


def resource_from_name(name: str) -> str:
    """Derive a human-readable resource label from a class name."""
    base = name
    for suffix in (
        "Controller",
        "ServiceImpl",
        "Service",
        "Repository",
        "Mapper",
        "Entity",
        "Dto",
        "DTO",
        "Request",
        "Response",
        "Model",
    ):
        if base.endswith(suffix):
            base = base[: -len(suffix)]
            break
    if not base:
        return name.lower()
    spaced = re.sub(r"([a-z])([A-Z])", r"\1 \2", base)
    return spaced.lower()


def summarize_class_static(class_name: str, class_type: str) -> tuple[str, list[str]]:
    """Return (summary, responsibilities) for a class."""
    resource = resource_from_name(class_name)
    templates = {
        "controller": (
            f"Exposes REST endpoints for {resource} operations.",
            [f"HTTP API for {resource}"],
        ),
        "service": (
            f"Implements business logic for {resource} operations.",
            [f"Business rules for {resource}"],
        ),
        "repository": (
            f"Provides persistence access for {resource} data.",
            [f"Data access for {resource}"],
        ),
        "entity": (
            "Represents a Sakila database table/domain entity.",
            ["Domain persistence model"],
        ),
        "dto": (
            "Defines request/response data transfer structures.",
            ["API payload structures"],
        ),
        "mapper": (
            "Maps between domain entities and DTO/value objects.",
            ["Object mapping"],
        ),
        "config": (
            "Configures Spring application infrastructure.",
            ["Application configuration"],
        ),
        "enum": (
            f"Defines enumerated values for {resource}.",
            ["Domain enumeration"],
        ),
        "constant": (
            f"Defines constants used by {resource} modules.",
            ["Shared constants"],
        ),
    }
    summary, responsibilities = templates.get(
        class_type,
        (f"Defines {resource} related application code.", [f"{class_type} component"]),
    )
    return summary, responsibilities


def summarize_method_static(method_name: str) -> str:
    """Generate a simple summary from a camelCase method name."""
    spaced = re.sub(r"([a-z])([A-Z])", r"\1 \2", method_name).lower()
    return f"Handles {spaced} operation."


def summarize_endpoint_static(http_method: str) -> str:
    """Return a static summary based on HTTP verb."""
    method = http_method.upper()
    mapping = {
        "GET": "Retrieves resource data.",
        "POST": "Creates or authenticates resource data.",
        "PUT": "Updates resource data.",
        "PATCH": "Updates resource data.",
        "DELETE": "Deletes resource data.",
    }
    return mapping.get(method, "Handles API request.")


MODULE_SEGMENT_HINTS: dict[str, str] = {
    "security": "Authentication, authorization, JWT filters, and security configuration",
    "controller": "REST API controllers that expose HTTP endpoints",
    "service": "Business logic, orchestration, and application services",
    "repository": "Persistence layer repositories and data access",
    "entity": "JPA/Hibernate domain entities mapped to database tables",
    "dto": "Request/response DTOs and API payload structures",
    "mapper": "MapStruct mappers translating between entities and DTOs",
    "config": "Spring Boot configuration and infrastructure beans",
    "constant": "Shared constants, enums, and domain value definitions",
    "assembler": "HATEOAS assemblers and hypermedia link builders",
    "filter": "Servlet filters and request/response interceptors",
    "exception": "Custom exceptions and centralized error handling",
    "util": "Utility helpers and shared helper functions",
    "common": "Shared cross-cutting application components",
    "model": "Domain models and value objects",
    "domain": "Core domain objects and business entities",
    "app": "Application entry point and bootstrap configuration",
}


def _infer_display_class_type(raw: dict) -> str:
    """Refine unknown class types using naming conventions."""
    class_type = str(raw.get("class_type", "unknown") or "unknown")
    if class_type != "unknown":
        return class_type
    name = raw.get("name", "")
    suffix_map = {
        "Filter": "filter",
        "Provider": "provider",
        "Config": "config",
        "Token": "token",
        "Handler": "handler",
        "Interceptor": "interceptor",
        "Advice": "advice",
        "Exception": "exception",
    }
    for suffix, label in suffix_map.items():
        if name.endswith(suffix):
            return label
    return "component"


def _class_type_phrase(class_type: str, count: int) -> str:
    labels = {
        "controller": "controller",
        "service": "service",
        "repository": "repository",
        "entity": "entity",
        "dto": "DTO",
        "mapper": "mapper",
        "config": "config",
        "enum": "enum",
        "constant": "constant",
        "unknown": "other",
        "filter": "filter",
        "provider": "provider",
        "token": "token",
        "handler": "handler",
        "component": "component",
    }
    label = labels.get(class_type, class_type)
    suffix = "s" if count != 1 else ""
    return f"{count} {label}{suffix}"


def summarize_module_static(package: str, classes: list[dict]) -> str:
    """
    Build a developer-friendly module description from package name and classes.

    Uses package segment heuristics, class-type distribution, notable class names,
    and REST endpoint counts to help reviewers locate responsibilities quickly.
    """
    if not classes:
        return "Empty module with no parsed classes."

    module_name = package.split(".")[-1] if package and package != "default" else "default"
    segments = [s.lower() for s in package.split(".") if s]

    role_hint = ""
    for segment in reversed(segments):
        if segment in MODULE_SEGMENT_HINTS:
            role_hint = MODULE_SEGMENT_HINTS[segment]
            break
    if not role_hint:
        role_hint = f"Application code grouped under the `{module_name}` package"

    type_counts: dict[str, int] = {}
    class_names: list[str] = []
    endpoint_count = 0
    for raw in classes:
        class_type = _infer_display_class_type(raw)
        type_counts[class_type] = type_counts.get(class_type, 0) + 1
        name = raw.get("name", "")
        if name:
            class_names.append(name)
        if class_type == "controller":
            endpoint_count += sum(
                1 for m in raw.get("methods", []) if m.get("http_method")
            )

    type_breakdown = ", ".join(
        _class_type_phrase(t, c)
        for t, c in sorted(type_counts.items(), key=lambda x: (-x[1], x[0]))
    )
    notable = ", ".join(sorted(class_names)[:6])
    if len(class_names) > 6:
        notable += f", +{len(class_names) - 6} more"

    parts = [
        f"{role_hint}.",
        f"Contains {len(classes)} class(es) ({type_breakdown}).",
    ]
    if notable:
        parts.append(f"Notable classes: {notable}.")
    if endpoint_count:
        parts.append(f"Exposes {endpoint_count} REST endpoint(s) from this module.")

    return " ".join(parts)


def method_has_meaningful_verb(method_name: str) -> bool:
    """Return True when method name starts with a business verb."""
    lower = method_name.lower()
    return any(lower.startswith(verb) or verb in lower for verb in MEANINGFUL_VERBS)


def method_has_rest_annotation(annotations: list[str]) -> bool:
    """Return True when method has Spring mapping annotations."""
    mapping_prefixes = (
        "@GetMapping",
        "@PostMapping",
        "@PutMapping",
        "@PatchMapping",
        "@DeleteMapping",
        "@RequestMapping",
    )
    return any(any(ann.startswith(prefix) for prefix in mapping_prefixes) for ann in annotations)


def method_has_security_annotation(annotations: list[str]) -> bool:
    """Return True when method has security annotations."""
    return any(
        ann.startswith(prefix)
        for ann in annotations
        for prefix in ("@Secured", "@PreAuthorize", "@RolesAllowed")
    )
