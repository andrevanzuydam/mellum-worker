import pytest
from chunks import chunk


def test_even_and_uneven_splits():
    assert chunk([1, 2, 3, 4], 2) == [[1, 2], [3, 4]]
    assert chunk([1, 2, 3, 4, 5], 2) == [[1, 2], [3, 4], [5]]


def test_empty_and_oversized():
    assert chunk([], 3) == []
    assert chunk(["a"], 5) == [["a"]]


def test_size_below_one_raises():
    with pytest.raises(ValueError):
        chunk([1], 0)
