import ast
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
from synth_breaks import KINDS, break_line, fix_call, string_lines, with_break


def does_not_parse(src):
    try:
        ast.parse(src)
    except SyntaxError:
        return True
    return False


def test_doubled_quote_closes_the_string_twice():
    assert break_line("    assert initials('ada') == 'A.'", "doubled-quote") == "    assert initials('ada') == 'A.''"


def test_cut_quote_drops_the_closing_quote():
    assert break_line('    assert initials("lovelace") == "L.O."', "cut-quote") == '    assert initials("lovelace") == "L.O.'


def test_json_brace_leaks_onto_the_line_end():
    assert break_line("    return name.lower()", "json-brace") == "    return name.lower()}"


@pytest.mark.parametrize("kind", KINDS)
def test_every_kind_breaks_the_file(kind):
    src = "def f(x):\n    return 'a' + x\n"
    line = "    return 'a' + x"
    assert does_not_parse(src.replace(line, break_line(line, kind)))


def test_a_line_without_a_plain_string_has_none_to_break():
    assert break_line("    return x + 1", "doubled-quote") is None
    assert break_line('    """Docstring."""', "cut-quote") is None


def test_string_lines_skip_comments_docstrings_and_blank_lines():
    src = 'import re\n# a "quoted" comment\ndef f():\n    """Doc."""\n    return "x"\n'
    assert string_lines(src) == ['    return "x"']


def test_with_break_changes_one_line_and_says_which():
    src = "x = 'a'\ny = 'b'\n"
    broken, line = with_break(src, "y = 'b'", "doubled-quote")
    assert broken == "x = 'a'\ny = 'b''\n" and line == "y = 'b''"


def test_fix_call_is_an_edit_back_to_the_original_line():
    call = fix_call("tests/test_a.py", "y = 'b''", "y = 'b'", "call-1")
    assert call["function"]["name"] == "edit"
    args = json.loads(call["function"]["arguments"])
    assert args == {"path": "tests/test_a.py", "edits": [{"oldText": "y = 'b''", "newText": "y = 'b'"}]}
