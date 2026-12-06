import pytest
from versions import compare_versions, parse_version


def test_parse_forms():
    assert parse_version("1.4.2") == (1, 4, 2) and parse_version("v2.0") == (2, 0, 0)
    assert parse_version(" V3 ") == (3, 0, 0) and parse_version("10.0.11") == (10, 0, 11)


def test_bad_versions_raise():
    for bad in ("1.x", "", "1.2.3.4", "v", "1..2", "-1.0"):
        with pytest.raises(ValueError):
            parse_version(bad)


def test_compare():
    assert compare_versions("1.10", "1.9.9") == 1 and compare_versions("v1", "1.0.0") == 0
    assert compare_versions("0.9", "1") == -1
