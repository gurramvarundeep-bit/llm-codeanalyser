"""Endpoint normalization agent."""

from __future__ import annotations

from agents.state import AnalysisState
from analyzer.merger import extract_endpoints_from_classes


def run_endpoint_normalization(state: AnalysisState) -> AnalysisState:
    """Extract and normalize REST endpoints from parsed classes."""
    tracker = state.get("observability")
    errors = list(state.get("errors", []))
    parsed_classes = state.get("parsed_classes", [])

    if tracker:
        tracker.start_stage("endpoint_normalization")

    endpoints: list[dict] = []
    try:
        endpoints = extract_endpoints_from_classes(parsed_classes)
        if tracker:
            tracker.set_metric("endpoints_discovered", len(endpoints))
    except Exception as exc:
        errors.append(f"endpoint_normalization: {exc}")
        if tracker:
            tracker.add_error("endpoint_normalization", str(exc))

    if tracker:
        tracker.end_stage("endpoint_normalization")

    return {"endpoints": endpoints, "errors": errors}
