import pytest
from window import moving_average


def test_averages():
    assert moving_average([1, 2, 3, 4, 5], 3) == [2.0, 3.0, 4.0] and moving_average([4, 6], 1) == [4.0, 6.0]


def test_short_list():
    assert moving_average([1, 2], 3) == [] and moving_average([], 1) == []


def test_bad_size_raises():
    with pytest.raises(ValueError):
        moving_average([1, 2], 0)
