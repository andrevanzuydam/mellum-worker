"""Time windows used by reports."""


def day_bounds(day: date):
    """Start (inclusive) and end (exclusive) of a UTC calendar day, as aware datetimes."""
    start = datetime.combine(day, time.min, tzinfo=UTC)
    return start, start + timedelta(days=1)
