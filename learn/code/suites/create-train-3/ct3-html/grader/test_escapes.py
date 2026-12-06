from escapes import escape, unescape


def test_escape():
    assert escape('<a href="x">Tom & Jerry\'s</a>') == "&lt;a href=&quot;x&quot;&gt;Tom &amp; Jerry&#39;s&lt;/a&gt;"
    assert escape("") == "" and escape("plain") == "plain"


def test_unescape_leaves_others():
    assert unescape("&lt;b&gt; &copy; &amp;amp;") == "<b> &copy; &amp;"


def test_round_trip():
    for s in ("&amp;", "\"'\"", "a < b > c & d", "&lt;"):
        assert unescape(escape(s)) == s
