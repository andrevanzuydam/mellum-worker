import pytest
from kvparse import parse_pairs


def test_pairs_and_spaces():
    assert parse_pairs("a=1; b = two") == {"a": "1", "b": "two"}


def test_empty_pieces_skipped():
    assert parse_pairs(";x=;; ") == {"x": ""} and parse_pairs("") == {}


def test_bad_pieces_raise():
    for bad in ("a=1; b", "=3"):
        with pytest.raises(ValueError):
            parse_pairs(bad)
