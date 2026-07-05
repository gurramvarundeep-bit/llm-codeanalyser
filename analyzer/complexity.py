"""Approximate cyclomatic complexity for Java method bodies."""

from __future__ import annotations

import re

_COMPLEXITY_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"\bif\b"),
    re.compile(r"\belse\s+if\b"),
    re.compile(r"\bfor\b"),
    re.compile(r"\bwhile\b"),
    re.compile(r"\bcase\b"),
    re.compile(r"\bcatch\b"),
    re.compile(r"\bswitch\b"),
    re.compile(r"&&"),
    re.compile(r"\|\|"),
    re.compile(r"\?"),
]


def calculate_complexity(code: str) -> int:
    """Return approximate cyclomatic complexity (base score of 1)."""
    score = 1
    for pattern in _COMPLEXITY_PATTERNS:
        score += len(pattern.findall(code))
    return score


def complexity_level(score: int) -> str:
    """Map a complexity score to low, medium, or high."""
    if score <= 3:
        return "low"
    if score <= 7:
        return "medium"
    return "high"


def analyze_method_complexity(method_body: str) -> dict[str, int | str]:
    """Analyze a method body and return score plus level."""
    score = calculate_complexity(method_body)
    return {"score": score, "level": complexity_level(score)}
