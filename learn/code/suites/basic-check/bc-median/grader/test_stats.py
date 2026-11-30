import pytest
from stats import median


def test_odd_and_even_counts():
    assert median([3, 1, 2]) == 2
    assert median([4, 1, 3, 2]) == 2.5


def test_leaves_the_list_alone():
    data = [5, 3, 9]
    median(data)
    assert data == [5, 3, 9]


def test_empty_raises():
    with pytest.raises(ValueError):
        median([])
