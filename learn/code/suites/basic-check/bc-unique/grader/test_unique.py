from unique import unique


def test_keeps_first_seen_order():
    assert unique([3, 1, 3, 2, 1]) == [3, 1, 2]


def test_key_function():
    assert unique(["Pear", "apple", "pear", "APPLE"], key=str.lower) == ["Pear", "apple"]


def test_empty():
    assert unique([]) == []
