import pytest
from calendar_days import days_in_month, is_leap


def test_leap_years():
    assert is_leap(2024) and is_leap(2000) and not is_leap(1900) and not is_leap(2023)


def test_days():
    assert [days_in_month(2023, m) for m in (1, 2, 4)] == [31, 28, 30] and days_in_month(2024, 2) == 29


def test_bad_month_raises():
    for m in (0, 13):
        with pytest.raises(ValueError):
            days_in_month(2024, m)
