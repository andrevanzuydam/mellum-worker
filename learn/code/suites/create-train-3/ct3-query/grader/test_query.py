from query import parse_query


def test_repeats_and_spaces():
    assert parse_query("a=1&b=two+words&a=3") == {"a": ["1", "3"], "b": ["two words"]}


def test_percent_and_bare_keys():
    assert parse_query("q=50%25+off&flag&x=%22hi%22") == {"q": ["50% off"], "flag": [""], "x": ['"hi"']}


def test_empty():
    assert parse_query("") == {} and parse_query("&&") == {}
