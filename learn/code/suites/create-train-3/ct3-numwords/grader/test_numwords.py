import pytest
from numwords import in_words


def test_small():
    assert [in_words(n) for n in (0, 7, 13, 20, 42, 99)] == ["zero", "seven", "thirteen", "twenty", "forty-two",
                                                              "ninety-nine"]


def test_hundreds():
    assert in_words(100) == "one hundred" and in_words(105) == "one hundred and five"
    assert in_words(999) == "nine hundred and ninety-nine" and in_words(310) == "three hundred and ten"


def test_range():
    for bad in (-1, 1000):
        with pytest.raises(ValueError):
            in_words(bad)
