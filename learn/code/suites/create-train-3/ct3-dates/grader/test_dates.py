import pytest
from dates import parse_date


def test_three_forms():
    assert parse_date("2026-03-07") == (2026, 3, 7) and parse_date("07/03/2026") == (2026, 3, 7)
    assert parse_date(" 7 mar 2026 ") == (2026, 3, 7) and parse_date("31 DEC 1999") == (1999, 12, 31)


def test_out_of_range():
    for bad in ("2026-13-01", "2026-00-10", "32/01/2026", "0 Jan 2026"):
        with pytest.raises(ValueError):
            parse_date(bad)


def test_other_forms_raise():
    for bad in ("2026/03/07", "7 March 2026", "7 Xyz 2026", "", "03-07-2026"):
        with pytest.raises(ValueError):
            parse_date(bad)
