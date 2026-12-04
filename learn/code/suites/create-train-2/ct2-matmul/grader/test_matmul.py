import pytest
from matmul import identity, multiply


def test_multiply():
    assert multiply([[1, 2], [3, 4]], [[5, 6], [7, 8]]) == [[19, 22], [43, 50]]
    assert multiply([[1, 2, 3]], [[1], [2], [3]]) == [[14]]


def test_identity():
    m = [[2, 3], [4, 5]]
    assert identity(2) == [[1, 0], [0, 1]] and multiply(m, identity(2)) == m


def test_mismatch_raises():
    with pytest.raises(ValueError):
        multiply([[1, 2]], [[1, 2]])
