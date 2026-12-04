import pytest
from wrapping import wrap


def test_greedy():
    assert wrap("the quick brown fox jumps", 10) == ["the quick", "brown fox", "jumps"]


def test_long_word_and_empty():
    assert wrap("a extraordinary b", 5) == ["a", "extraordinary", "b"] and wrap("   ", 4) == []


def test_bad_width_raises():
    with pytest.raises(ValueError):
        wrap("hi", 0)
