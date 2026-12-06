from tags import find_tags


def test_tags_in_order():
    assert find_tags("#Python is fun #code_2026, really #python") == ["python", "code_2026"]


def test_not_tags():
    assert find_tags("a#b # #! email@x.com") == [] and find_tags("") == []


def test_ends_at_other_characters():
    assert find_tags("#one-two #three.four") == ["one", "three"]
