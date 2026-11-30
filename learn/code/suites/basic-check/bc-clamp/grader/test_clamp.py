import pytest
from clamp import clamp


def test_inside_and_at_the_ends():
    assert clamp(5, 1, 10) == 5
    assert clamp(1, 1, 10) == 1 and clamp(10, 1, 10) == 10


def test_outside_is_limited():
    assert clamp(-3, 0, 4) == 0 and clamp(9.5, 0, 4) == 4


def test_low_above_high_raises():
    with pytest.raises(ValueError):
        clamp(1, 5, 2)
