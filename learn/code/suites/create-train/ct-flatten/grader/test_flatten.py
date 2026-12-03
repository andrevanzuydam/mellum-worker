from flatten import flatten


def test_nested():
    assert flatten([1, [2, [3, [4]]], 5]) == [1, 2, 3, 4, 5]


def test_tuples_and_strings_stay_whole():
    assert flatten([(1, 2), ["ab", ["c"]]]) == [(1, 2), "ab", "c"]


def test_empty_lists():
    assert flatten([]) == [] and flatten([[], [[]]]) == []
