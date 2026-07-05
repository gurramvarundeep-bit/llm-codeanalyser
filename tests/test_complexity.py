"""Tests for complexity estimation."""

from analyzer.complexity import analyze_method_complexity, calculate_complexity, complexity_level


def test_simple_method_is_low_complexity() -> None:
    body = "return customerRepository.findById(id);"
    result = analyze_method_complexity(body)
    assert result["score"] == 1
    assert result["level"] == "low"
    assert complexity_level(calculate_complexity(body)) == "low"


def test_branching_method_is_higher_complexity() -> None:
    body = """
    if (id == null) {
        throw new IllegalArgumentException();
    }
    for (Customer c : customers) {
        try {
            process(c);
        } catch (Exception e) {
            log.error(e);
        }
    }
    """
    score = calculate_complexity(body)
    result = analyze_method_complexity(body)
    assert score >= 4
    assert result["level"] in {"medium", "high"}
