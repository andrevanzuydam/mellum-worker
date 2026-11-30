from initials import initials


def test_two_parts():
    assert initials("ada lovelace") == "A.L."


def test_hyphens_and_extra_spaces():
    assert initials("  jean-luc   picard ") == "J.L.P."


def test_blank_name():
    assert initials("") == "" and initials("   ") == ""
