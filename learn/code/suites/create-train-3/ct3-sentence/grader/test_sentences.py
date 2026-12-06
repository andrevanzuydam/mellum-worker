from sentences import tidy


def test_example():
    assert tidy(" hello  world .  it works ! ok") == "Hello world. It works! Ok"


def test_keeps_other_case_and_commas():
    assert tidy("the NASA plan , done?yes") == "The NASA plan, done?Yes" and tidy("a.b") == "A.B"


def test_empty_and_spaces():
    assert tidy("") == "" and tidy("   ") == ""
