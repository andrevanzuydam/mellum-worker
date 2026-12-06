import pytest
from ini import parse_ini


def test_sections_and_values():
    text = "top = 1\n[db]\nhost = local host\n# note\n\n; other\nname = \"  my db \"\n[web]\nport=80"
    assert parse_ini(text) == {"": {"top": "1"}, "db": {"host": "local host", "name": "  my db "}, "web": {"port": "80"}}


def test_empty():
    assert parse_ini("") == {} and parse_ini("[a]") == {"a": {}}


def test_bad_raise():
    for bad in ("[a]\nx=1\nx=2", "just words", "= value"):
        with pytest.raises(ValueError):
            parse_ini(bad)
