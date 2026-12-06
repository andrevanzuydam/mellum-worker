import pytest
from sizes import format_size, parse_size


def test_parse():
    assert parse_size("512") == 512 and parse_size("1.5 KB") == 1536 and parse_size(" 2mb ") == 2 * 1024 ** 2
    assert parse_size("1GB") == 1024 ** 3 and parse_size("0.3 B") == 0


def test_parse_bad():
    for bad in ("", "KB", "1.5 TB", "1,5 KB", "-1 KB", "1 K B"):
        with pytest.raises(ValueError):
            parse_size(bad)


def test_format():
    assert format_size(1536) == "1.5 KB" and format_size(1024) == "1 KB" and format_size(100) == "100 B"
    assert format_size(0) == "0 B" and format_size(5 * 1024 ** 3) == "5 GB"
