from vowels import vowel_counts


def test_counts():
    assert vowel_counts("Education is AUDIO") == {"a": 2, "e": 1, "i": 3, "o": 2, "u": 2}


def test_all_keys_present():
    assert vowel_counts("rhythm") == {"a": 0, "e": 0, "i": 0, "o": 0, "u": 0}


def test_empty():
    assert sum(vowel_counts("").values()) == 0
