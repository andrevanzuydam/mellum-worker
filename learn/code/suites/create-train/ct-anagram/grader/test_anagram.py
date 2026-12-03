from anagram import find_anagrams


def test_finds_in_order():
    assert find_anagrams("listen", ["enlist", "google", "inlets", "banana"]) == ["enlist", "inlets"]


def test_case_and_same_word():
    assert find_anagrams("Orchestra", ["cartHorse", "orchestra", "radishes"]) == ["cartHorse"]


def test_none():
    assert find_anagrams("abc", []) == []
