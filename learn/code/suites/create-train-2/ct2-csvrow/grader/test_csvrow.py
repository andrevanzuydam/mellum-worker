from csvrow import parse_row


def test_plain():
    assert parse_row("a,b, c") == ["a", "b", " c"] and parse_row("a,,b") == ["a", "", "b"]


def test_quoted():
    assert parse_row('1,"x, y",2') == ["1", "x, y", "2"] and parse_row('"say ""hi"""') == ['say "hi"']


def test_empty():
    assert parse_row("") == [""]
