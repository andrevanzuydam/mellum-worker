"""OpenCodeReasoning rows (satyrn-models' copy) as DeepSeek-format training rows."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from opencode_export import convert  # noqa: E402

ROW = {"prompt": [{"role": "user", "content": "Read n and print n squared."}],
       "completion": [{"role": "assistant", "content": "```python\nn = int(input())\nprint(n * n)\n```"}],
       "trace": "Square it.", "id": "abc", "source": "codeforces", "license": "cc-by-4.0"}


def test_thinking_on_puts_the_trace_in_the_thinking_and_the_answer_after_it():
    on = [r for r in convert(ROW) if r["mode"] == "on"][0]
    assert on["prompt"].endswith("<｜User｜>Read n and print n squared.<｜Assistant｜><｜think▁on｜><think>\n")
    assert on["completion"] == ("Square it.\n</think>\n\n```python\nn = int(input())\nprint(n * n)\n```"
                                "<｜end▁of▁sentence｜>")
    assert on["src"] == "opencode-reasoning#abc#on"


def test_thinking_off_teaches_the_answer_alone():
    off = [r for r in convert(ROW) if r["mode"] == "off"][0]
    assert off["prompt"].endswith("<｜Assistant｜><｜think▁off｜><think>\n\n</think>\n\n")
    assert off["completion"] == "```python\nn = int(input())\nprint(n * n)\n```<｜end▁of▁sentence｜>"


def test_a_row_whose_code_does_not_parse_or_has_no_trace_is_skipped():
    broken = dict(ROW, completion=[{"role": "assistant", "content": "```python\nprint('a'\n```"}])
    assert convert(broken) == []
    assert convert(dict(ROW, trace="  ")) == []
