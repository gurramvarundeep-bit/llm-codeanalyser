"""LangGraph workflow for agentic analysis mode."""

from __future__ import annotations

from typing import Any

from agents.architecture_agent import run_architecture_summary
from agents.chunk_planning_agent import run_chunk_planning
from agents.complexity_agent import run_complexity_enrichment
from agents.endpoint_agent import run_endpoint_normalization
from agents.file_discovery_agent import run_file_discovery
from agents.json_assembly_agent import run_json_assembly
from agents.llm_knowledge_agent import run_llm_knowledge
from agents.observability_agent import run_observability_report
from agents.repo_intake_agent import run_repo_intake
from agents.static_analysis_agent import run_static_analysis
from agents.state import AnalysisState
from agents.validation_agent import run_validation


def _merge_state(state: AnalysisState, update: AnalysisState) -> AnalysisState:
    merged = dict(state)
    merged.update(update)
    return merged  # type: ignore[return-value]


def _wrap_agent(fn):
    def node(state: AnalysisState) -> AnalysisState:
        update = fn(state)
        return _merge_state(state, update)

    return node


def build_graph() -> Any:
    """Build and compile the LangGraph analysis workflow."""
    try:
        from langgraph.graph import END, StateGraph
    except ImportError as exc:
        raise RuntimeError(
            "LangGraph is required for agentic mode. Install langgraph or use --mode standard/no-llm."
        ) from exc

    workflow = StateGraph(AnalysisState)

    workflow.add_node("repo_intake", _wrap_agent(run_repo_intake))
    workflow.add_node("file_discovery", _wrap_agent(run_file_discovery))
    workflow.add_node("static_analysis", _wrap_agent(run_static_analysis))
    workflow.add_node("complexity_enrichment", _wrap_agent(run_complexity_enrichment))
    workflow.add_node("chunk_planning", _wrap_agent(run_chunk_planning))
    workflow.add_node("llm_knowledge", _wrap_agent(run_llm_knowledge))
    workflow.add_node("endpoint_normalization", _wrap_agent(run_endpoint_normalization))
    workflow.add_node("architecture_summary", _wrap_agent(run_architecture_summary))
    workflow.add_node("validation", _wrap_agent(run_validation))
    workflow.add_node("json_assembly", _wrap_agent(run_json_assembly))
    workflow.add_node("observability_report", _wrap_agent(run_observability_report))

    workflow.set_entry_point("repo_intake")
    workflow.add_edge("repo_intake", "file_discovery")
    workflow.add_edge("file_discovery", "static_analysis")
    workflow.add_edge("static_analysis", "complexity_enrichment")
    workflow.add_edge("complexity_enrichment", "chunk_planning")
    workflow.add_edge("chunk_planning", "llm_knowledge")
    workflow.add_edge("llm_knowledge", "endpoint_normalization")
    workflow.add_edge("endpoint_normalization", "architecture_summary")
    workflow.add_edge("architecture_summary", "validation")
    workflow.add_edge("validation", "json_assembly")
    workflow.add_edge("json_assembly", "observability_report")
    workflow.add_edge("observability_report", END)

    return workflow.compile()


def run_agentic_analysis(initial_state: AnalysisState) -> AnalysisState:
    """Execute the full agentic workflow using LangGraph."""
    app = build_graph()
    return app.invoke(initial_state)
