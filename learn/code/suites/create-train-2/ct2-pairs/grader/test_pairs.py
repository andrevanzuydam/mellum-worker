from pairs import pairs_summing_to


def test_pairs():
    assert pairs_summing_to([1, 5, 3, 4, 2], 6) == [(1, 5), (2, 4)]


def test_no_duplicates_and_needs_two_positions():
    assert pairs_summing_to([3, 3, 3], 6) == [(3, 3)] and pairs_summing_to([3], 6) == []


def test_none():
    assert pairs_summing_to([], 1) == [] and pairs_summing_to([1, 2], 10) == []
