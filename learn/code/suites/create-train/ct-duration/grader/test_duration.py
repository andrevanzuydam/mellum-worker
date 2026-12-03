import pytest
from duration import parse_duration


def test_parts():
    assert parse_duration("1h30m") == 5400 and parse_duration("45s") == 45


def test_skipped_part():
    assert parse_duration("2h5s") == 7205


def test_bad_input_raises():
    for bad in ("", "5x", "30m1h", "h"):
        with pytest.raises(ValueError):
            parse_duration(bad)
