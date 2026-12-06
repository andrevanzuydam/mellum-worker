import pytest
from money import format_money, parse_money


def test_format():
    assert format_money(123456) == "$1,234.56" and format_money(5) == "$0.05"
    assert format_money(-250) == "-$2.50" and format_money(100000000) == "$1,000,000.00"


def test_parse_round_trip():
    for cents in (0, 7, 99, 100, 123456, -250, 100000000):
        assert parse_money(format_money(cents)) == cents
    assert parse_money(" $1234.50 ") == 123450


def test_bad_text_raises():
    for bad in ("1.00", "$1.5", "$1,23.00", "$abc", ""):
        with pytest.raises(ValueError):
            parse_money(bad)
