import pytest
from ordinals import ordinal, ordinals


def test_suffixes():
    got = [ordinal(n) for n in (0, 1, 2, 3, 4, 11, 12, 13, 21, 22, 23, 101, 102, 111, 112, 212)]
    assert got == ["0th", "1st", "2nd", "3rd", "4th", "11th", "12th", "13th", "21st", "22nd", "23rd", "101st",
                   "102nd", "111th", "112th", "212th"]


def test_negative_raises():
    with pytest.raises(ValueError):
        ordinal(-1)


def test_list():
    assert ordinals(["a", "b"]) == ["1st: a", "2nd: b"] and ordinals([]) == []
