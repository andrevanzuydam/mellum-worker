import pytest
from truncate import truncate


def test_fits():
    assert truncate("short", 10) == "short" and truncate("exact", 5) == "exact"


def test_cut_to_width():
    out = truncate("a long sentence", 8)
    assert out == "a lon..." and len(out) == 8


def test_small_width_raises():
    with pytest.raises(ValueError):
        truncate("anything", 3)
