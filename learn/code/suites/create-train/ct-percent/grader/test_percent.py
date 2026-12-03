import pytest
from percent import percent


def test_formats_one_decimal():
    assert percent(17, 40) == "42.5%" and percent(1, 3) == "33.3%"


def test_whole_and_over():
    assert percent(5, 5) == "100.0%" and percent(3, 2) == "150.0%"


def test_zero_whole_raises():
    with pytest.raises(ZeroDivisionError):
        percent(1, 0)
