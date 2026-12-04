from brackets import first_error, is_balanced


def test_balanced():
    assert is_balanced("f(a[1], {b: 2})") and is_balanced("")


def test_unbalanced():
    assert not is_balanced("(]") and not is_balanced("((") and not is_balanced(")")


def test_first_error():
    assert first_error("a(b]") == 3 and first_error("x((y)") == 1 and first_error("[]") is None
