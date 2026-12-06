from words import split_words


def test_camel_and_capitals():
    assert split_words("parseHTTPResponse") == ["parse", "http", "response"]
    assert split_words("XMLParser") == ["xml", "parser"] and split_words("getID") == ["get", "id"]


def test_separators():
    assert split_words("user_id-2") == ["user", "id", "2"] and split_words("big  red-Box") == ["big", "red", "box"]


def test_empty():
    assert split_words("") == [] and split_words("__") == []
