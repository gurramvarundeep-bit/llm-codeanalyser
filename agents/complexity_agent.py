"""Complexity enrichment agent."""

from __future__ import annotations

from agents.state import AnalysisState
from analyzer.complexity import analyze_method_complexity


def run_complexity_enrichment(state: AnalysisState) -> AnalysisState:
    """Recompute or verify complexity scores on parsed methods."""
    tracker = state.get("observability")
    errors = list(state.get("errors", []))
    parsed_classes = list(state.get("parsed_classes", []))

    if tracker:
        tracker.start_stage("complexity_enrichment")

    try:
        for cls in parsed_classes:
            for method in cls.get("methods", []):
                body = method.get("body", "")
                if body:
                    result = analyze_method_complexity(body)
                    method["complexity_score"] = result["score"]
                    method["complexity_level"] = result["level"]
    except Exception as exc:
        errors.append(f"complexity_enrichment: {exc}")
        if tracker:
            tracker.add_error("complexity_enrichment", str(exc))

    if tracker:
        tracker.end_stage("complexity_enrichment")

    return {"parsed_classes": parsed_classes, "errors": errors}
