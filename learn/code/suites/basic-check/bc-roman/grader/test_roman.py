import pytest
from roman import to_roman


def test_simple_and_subtractive():
    assert [to_roman(n) for n in (1, 4, 9, 14, 40)] == ["I", "IV", "IX", "XIV", "XL"]


def test_large_numbers():
    assert to_roman(1994) == "MCMXCIV" and to_roman(3999) == "MMMCMXCIX"


def test_out_of_range_raises():
    for n in (0, -1, 4000):
        with pytest.raises(ValueError):
            to_roman(n)
