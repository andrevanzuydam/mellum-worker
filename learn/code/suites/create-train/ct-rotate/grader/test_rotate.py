from rotate import rotate


def test_right_and_left():
    assert rotate([1, 2, 3, 4], 1) == [4, 1, 2, 3]
    assert rotate([1, 2, 3, 4], -1) == [2, 3, 4, 1]


def test_large_k_and_no_change_to_input():
    data = [1, 2, 3]
    assert rotate(data, 7) == [3, 1, 2]
    assert data == [1, 2, 3]


def test_empty():
    assert rotate([], 3) == []
