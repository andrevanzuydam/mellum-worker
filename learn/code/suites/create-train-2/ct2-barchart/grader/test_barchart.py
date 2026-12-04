import pytest
from barchart import bar_chart


def test_sorted_lines():
    assert bar_chart({"b": 2, "a": 3}) == ["a | ***", "b | **"]


def test_zero_and_empty():
    assert bar_chart({"x": 0}) == ["x | "] and bar_chart({}) == []


def test_negative_raises():
    with pytest.raises(ValueError):
        bar_chart({"a": -1})
