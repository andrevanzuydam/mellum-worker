import pytest
from clock import format_clock, to_seconds


def test_to_seconds():
    assert to_seconds("2:05") == 125 and to_seconds(" 1:02:03 ") == 3723 and to_seconds("0:00") == 0


def test_format():
    assert format_clock(65) == "1:05" and format_clock(3723) == "1:02:03" and format_clock(0) == "0:00"
    assert format_clock(3600) == "1:00:00"


def test_bad_raise():
    for bad in ("2:5", "1:60", "1:2:3", "abc", "5", "1:00:00:00", ""):
        with pytest.raises(ValueError):
            to_seconds(bad)
