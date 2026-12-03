from wordcount import count_words


def test_counts_in_lower_case():
    assert count_words("The cat and the hat") == {"the": 2, "cat": 1, "and": 1, "hat": 1}


def test_punctuation_separates():
    assert count_words("one,two;one") == {"one": 2, "two": 1}


def test_empty():
    assert count_words("") == {}
