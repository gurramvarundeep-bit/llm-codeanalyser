"""A2A-inspired internal agent contracts."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AgentContract:
    """Lightweight contract describing an internal analysis agent."""

    name: str
    role: str
    capability: str
    input_fields: list[str]
    output_fields: list[str]
    uses_llm: bool
    observability_tags: list[str]
    failure_policy: str


def get_agent_contracts() -> dict[str, AgentContract]:
    """Return the registry of agent contracts keyed by agent name."""
    contracts = [
        AgentContract(
            name="repo_intake",
            role="Resolve and validate repository input",
            capability="Clone or resolve local/GitHub repository paths",
            input_fields=["config", "repo_path", "repo_url", "force_clone"],
            output_fields=["resolved_repo_path"],
            uses_llm=False,
            observability_tags=["repo", "intake"],
            failure_policy="fail_fast",
        ),
        AgentContract(
            name="file_discovery",
            role="Discover analyzable source files",
            capability="Walk repository and filter relevant files",
            input_fields=["resolved_repo_path", "config"],
            output_fields=["files"],
            uses_llm=False,
            observability_tags=["discovery", "files"],
            failure_policy="continue_with_error",
        ),
        AgentContract(
            name="static_analysis",
            role="Parse source files",
            capability="Extract classes, methods, and Spring metadata",
            input_fields=["files", "resolved_repo_path"],
            output_fields=["parsed_classes"],
            uses_llm=False,
            observability_tags=["static", "java"],
            failure_policy="continue_with_error",
        ),
        AgentContract(
            name="complexity_enrichment",
            role="Enrich methods with complexity scores",
            capability="Approximate cyclomatic complexity",
            input_fields=["parsed_classes"],
            output_fields=["parsed_classes"],
            uses_llm=False,
            observability_tags=["complexity"],
            failure_policy="continue_with_error",
        ),
        AgentContract(
            name="chunk_planning",
            role="Plan token-aware LLM chunks",
            capability="Split files into bounded chunks",
            input_fields=["files", "config"],
            output_fields=["chunks"],
            uses_llm=False,
            observability_tags=["chunking", "tokens"],
            failure_policy="continue_with_error",
        ),
        AgentContract(
            name="llm_knowledge",
            role="LLM enrichment",
            capability="Summarize chunks and project context",
            input_fields=["chunks", "parsed_classes", "config"],
            output_fields=["llm_results"],
            uses_llm=True,
            observability_tags=["llm", "enrichment"],
            failure_policy="continue_with_error",
        ),
        AgentContract(
            name="endpoint_normalization",
            role="Normalize REST endpoints",
            capability="Deduplicate and normalize endpoint metadata",
            input_fields=["parsed_classes"],
            output_fields=["endpoints"],
            uses_llm=False,
            observability_tags=["endpoints", "api"],
            failure_policy="continue_with_error",
        ),
        AgentContract(
            name="architecture_summary",
            role="Build architecture summary",
            capability="Merge static and LLM architecture insights",
            input_fields=["parsed_classes", "llm_results"],
            output_fields=["project_analysis"],
            uses_llm=True,
            observability_tags=["architecture"],
            failure_policy="continue_with_error",
        ),
        AgentContract(
            name="validation",
            role="Validate output schema",
            capability="Ensure ProjectAnalysis is valid",
            input_fields=["project_analysis"],
            output_fields=["project_analysis"],
            uses_llm=False,
            observability_tags=["validation"],
            failure_policy="continue_with_error",
        ),
        AgentContract(
            name="json_assembly",
            role="Write final JSON output",
            capability="Serialize and persist analysis JSON",
            input_fields=["project_analysis", "output_path"],
            output_fields=["project_analysis"],
            uses_llm=False,
            observability_tags=["output", "json"],
            failure_policy="fail_fast",
        ),
        AgentContract(
            name="observability_report",
            role="Write observability report",
            capability="Persist timing and metrics report",
            input_fields=["observability"],
            output_fields=[],
            uses_llm=False,
            observability_tags=["observability", "metrics"],
            failure_policy="continue_with_error",
        ),
    ]
    return {contract.name: contract for contract in contracts}
