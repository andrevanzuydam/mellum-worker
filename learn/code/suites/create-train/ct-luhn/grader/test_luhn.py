from luhn import is_valid


def test_valid_numbers():
    assert is_valid("4539 3195 0343 6467") and is_valid("059")


def test_invalid_checksum():
    assert not is_valid("8273 1232 7352 0569")


def test_bad_characters_and_short():
    assert not is_valid("055-444-285") and not is_valid("0") and not is_valid(" 0 ")
