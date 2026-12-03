from grouping import group_by_length


def test_groups_keep_order():
    assert group_by_length(["bb", "a", "cc", "ddd"]) == {1: ["a"], 2: ["bb", "cc"], 3: ["ddd"]}


def test_keys_sorted():
    assert list(group_by_length(["xyz", "q", "pq"])) == [1, 2, 3]


def test_empty():
    assert group_by_length([]) == {}
