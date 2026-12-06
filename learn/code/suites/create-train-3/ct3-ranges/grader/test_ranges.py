import pytest
from ranges import format_ranges, parse_ranges


def test_parse():
    assert parse_ranges("1-3, 5,7-8") == [1, 2, 3, 5, 7, 8] and parse_ranges("4,2-4") == [2, 3, 4]
    assert parse_ranges("") == []


def test_parse_bad():
    for bad in ("3-1", "a", "1-", "1,,2", "1-2-3"):
        with pytest.raises(ValueError):
            parse_ranges(bad)


def test_format():
    assert format_ranges([1, 2, 3, 5, 6]) == "1-3,5,6" and format_ranges([]) == ""
    assert format_ranges([9, 8, 7, 10, 1]) == "1,7-10" and parse_ranges(format_ranges([4, 5, 6, 9])) == [4, 5, 6, 9]
