import pytest
from mask import mask_number


def test_masks_all_but_last_four():
    assert mask_number("4111 1111 1111 1234") == "**** **** **** 1234"
    assert mask_number("12-345-6789") == "**-***-6789" and mask_number("123456") == "**3456"


def test_short_stays():
    assert mask_number("1234") == "1234" and mask_number("") == "" and mask_number("1 2") == "1 2"


def test_bad_character_raises():
    for bad in ("1234 abcd", "12.34"):
        with pytest.raises(ValueError):
            mask_number(bad)
