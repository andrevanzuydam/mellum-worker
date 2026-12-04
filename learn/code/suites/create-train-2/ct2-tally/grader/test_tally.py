from tally import results, winner


def test_winner():
    assert winner(["b", "a", "b", "c"]) == "b"


def test_tie_and_empty():
    assert winner(["z", "y"]) == "y" and winner([]) is None


def test_results_order():
    assert results(["c", "a", "c", "b", "a"]) == [("a", 2), ("c", 2), ("b", 1)]
