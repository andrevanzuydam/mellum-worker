import pytest
from angles import parse_angle


def test_values():
    assert parse_angle("12°30'15\"") == 12.5042 and parse_angle("0°30'0\"") == 0.5


def test_hemispheres_and_spaces():
    assert parse_angle("45°0'0\"S") == -45.0 and parse_angle("10°15'0\" W") == -10.25
    assert parse_angle(" 33° 55' 12\" N ") == 33.92


def test_bad_raise():
    for bad in ("12°60'0\"", "12°0'60\"", "12 degrees", "", "12°30'15\"Q"):
        with pytest.raises(ValueError):
            parse_angle(bad)
