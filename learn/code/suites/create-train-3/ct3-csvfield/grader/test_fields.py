from fields import join_fields, quote_field


def test_plain_values_stay():
    assert quote_field("abc") == "abc" and quote_field("") == "" and quote_field("a b") == "a b"


def test_quoted_values():
    assert quote_field('say "hi"') == '"say ""hi"""'
    assert quote_field("a,b") == '"a,b"' and quote_field("two\nlines") == '"two\nlines"'
    assert quote_field('"') == '""""'


def test_join():
    assert join_fields(["x", "1,2", 'q"q', ""]) == 'x,"1,2","q""q",'
    assert join_fields([]) == ""
