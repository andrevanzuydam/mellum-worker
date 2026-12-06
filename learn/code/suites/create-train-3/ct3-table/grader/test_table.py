from table import render


def test_layout():
    out = render(["name", "qty"], [["apple", 3], ["fig", 12]])
    assert out == "name  | qty\n------+----\napple | 3  \nfig   | 12 "


def test_header_only():
    assert render(["a", "bb"], []) == "a | bb\n--+---"


def test_lines_are_equal_width():
    lines = render(["x"], [["longer cell"], [1]]).split("\n")
    assert len({len(line) for line in lines}) == 1 and not render(["x"], []).endswith("\n")
