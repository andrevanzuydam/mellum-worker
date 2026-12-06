import pytest
from template import fill


def test_placeholders():
    assert fill("Hi {name}, you are {age}.", {"name": "Ann", "age": 30}) == "Hi Ann, you are 30."
    assert fill("{a}{a}", {"a": "x"}) == "xx"


def test_doubled_braces_and_plain():
    assert fill("{{{x}}}", {"x": 1}) == "{1}" and fill("no fields", {}) == "no fields" and fill("", {}) == ""


def test_missing_name_raises():
    with pytest.raises(KeyError):
        fill("{who}", {})
