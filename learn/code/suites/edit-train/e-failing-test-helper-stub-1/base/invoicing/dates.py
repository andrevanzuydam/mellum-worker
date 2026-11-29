"""Calendar helpers."""
from datetime import date, timedelta


def is_business_day(day: date) -> bool:
    return day.weekday() < 5


def add_business_days(start: date, days: int) -> date:
    """The date `days` business days (Mon-Fri) after `start`."""
    raise NotImplementedError
