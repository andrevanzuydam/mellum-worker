import pytest
from matrix import transpose


def test_rectangular():
    assert transpose([[1, 2, 3], [4, 5, 6]]) == [[1, 4], [2, 5], [3, 6]]


def test_single_row_and_empty():
    assert transpose([[7, 8]]) == [[7], [8]] and transpose([]) == []


def test_ragged_raises():
    with pytest.raises(ValueError):
        transpose([[1, 2], [3]])
