from intervals import merge


def test_overlapping_and_unsorted():
    assert merge([(5, 8), (1, 3), (2, 4)]) == [(1, 4), (5, 8)]


def test_touching_merge_and_contained():
    assert merge([(1, 2), (2, 3), (0, 10)]) == [(0, 10)]


def test_empty():
    assert merge([]) == []
