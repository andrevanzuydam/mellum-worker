from case import camel_to_snake, snake_to_camel


def test_snake_to_camel():
    assert snake_to_camel("read_file_now") == "readFileNow"


def test_camel_to_snake():
    assert camel_to_snake("readFileNow") == "read_file_now"


def test_one_word():
    assert snake_to_camel("name") == "name" and camel_to_snake("name") == "name"
