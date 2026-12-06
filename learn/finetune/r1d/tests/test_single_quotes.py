"""Rewriting the teacher's double-quoted strings to single quotes, in the code its write calls hold."""
import ast
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from single_quotes import requote, requote_text  # noqa: E402


def test_plain_and_empty_strings_switch_to_single_quotes():
    src = 'x = ""\ny = "abc"\n'
    assert requote(src) == "x = ''\ny = 'abc'\n"


def test_a_string_holding_double_quotes_switches_and_drops_the_escape():
    src = 'raise ValueError("Unit must be \\"C\\" or \\"F\\"")\n'
    assert requote(src) == "raise ValueError('Unit must be \"C\" or \"F\"')\n"


def test_docstrings_f_strings_and_strings_holding_a_single_quote_stay():
    src = 'def f(n):\n    """Doc."""\n    a = f"{n}"\n    return "it\'s"\n'
    out = requote(src)
    assert '"""Doc."""' in out and "\"it's\"" in out
    assert ast.dump(ast.parse(out)) == ast.dump(ast.parse(src))


def test_code_that_does_not_parse_is_left_alone():
    src = 'return"\n'
    assert requote(src) == src


def test_requote_text_rewrites_python_write_calls_only():
    py = {"path": "a.py", "content": 'x = ""\n'}
    md = {"path": "notes.md", "content": 'say "hi"\n'}
    call = "<｜tool▁sep｜>write\n```json\n{}\n```<｜tool▁call▁end｜>"
    text = call.format(json.dumps(py)) + call.format(json.dumps(md))
    out = requote_text(text)
    assert json.dumps({"path": "a.py", "content": "x = ''\n"}) in out
    assert json.dumps(md) in out


def test_requote_text_rewrites_an_edit_new_text_but_never_its_old_text():
    args = {"path": "a.py", "edits": [{"oldText": '    x = ""', "newText": '    x = ""\n    y = "b"'}]}
    text = "<｜tool▁sep｜>edit\n```json\n" + json.dumps(args) + "\n```<｜tool▁call▁end｜>"
    out = json.loads(requote_text(text).split("```json\n")[1].split("\n```")[0])
    assert out["edits"][0]["oldText"] == '    x = ""'
    assert out["edits"][0]["newText"] == "    x = ''\n    y = 'b'"
