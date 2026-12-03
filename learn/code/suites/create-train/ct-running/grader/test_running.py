from running import running_max, running_total


def test_total():
    assert running_total([1, 2, 3]) == [1, 3, 6] and running_total([5, -5, 2]) == [5, 0, 2]


def test_max():
    assert running_max([3, 1, 4, 1, 5]) == [3, 3, 4, 4, 5]


def test_empty():
    assert running_total([]) == [] and running_max([]) == []
