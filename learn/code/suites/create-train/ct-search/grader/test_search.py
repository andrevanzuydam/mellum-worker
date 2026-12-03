from search import binary_search


def test_found_at_any_place():
    items = [1, 3, 5, 7, 9, 11]
    assert [binary_search(items, x) for x in items] == [0, 1, 2, 3, 4, 5]


def test_missing():
    assert binary_search([1, 3, 5], 4) == -1 and binary_search([1, 3, 5], 99) == -1


def test_empty():
    assert binary_search([], 1) == -1
