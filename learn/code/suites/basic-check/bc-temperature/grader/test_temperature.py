import pytest
from temperature import to_celsius


def test_celsius_passes_through():
    assert to_celsius("21.5C") == 21.5 and to_celsius(" -4 c ") == -4.0


def test_fahrenheit_converts():
    assert to_celsius("70F") == 21.1 and to_celsius("32f") == 0.0


def test_bad_readings_raise():
    for bad in ("", "21", "C21", "21K", "abcF"):
        with pytest.raises(ValueError):
            to_celsius(bad)
