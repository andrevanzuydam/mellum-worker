"""Tool-calling scorecard: frozen error situations from real runs, and how the next call is scored."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from scorecard import score, situations  # noqa: E402

TOOLS = [{"type": "function", "function": {"name": n}} for n in ("read", "bash", "edit")]
FAILED = {"name": "bash", "arguments": '{"command": "pytest"}'}


def _call(name, arguments):
    return {"tool_calls": [{"function": {"name": name, "arguments": arguments}}]}


def test_a_changed_valid_call_scores_on_every_count():
    s = score(FAILED, _call("read", '{"path": "a.py"}'), TOOLS)
    assert s == {"called": True, "known_tool": True, "arguments_ok": True, "changed": True}


def test_the_same_call_again_is_not_a_change():
    s = score(FAILED, _call("bash", '{"command":  "pytest"}'), TOOLS)
    assert s["arguments_ok"] and not s["changed"]


def test_a_call_whose_arguments_do_not_parse_or_are_empty_fails_arguments():
    assert not score(FAILED, _call("edit", '{"path": "a.py", "edits": [}'), TOOLS)["arguments_ok"]
    assert not score(FAILED, _call("edit", "{}"), TOOLS)["arguments_ok"]


def test_an_invented_tool_and_plain_text_are_told_apart():
    assert not score(FAILED, _call("python", '{"code": "1"}'), TOOLS)["known_tool"]
    s = score(FAILED, {"content": "I will run the tests."}, TOOLS)
    assert s == {"called": False, "known_tool": False, "arguments_ok": False, "changed": False}


def _trace(tmp_path, rows):
    f = tmp_path / "trace.jsonl"
    f.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    return f


def _request(messages):
    return {"type": "provider_request", "payload": {
        "messages": messages, "tools": TOOLS, "chat_template_kwargs": {"enable_thinking": False}}}


def test_a_situation_is_the_request_that_answers_a_failed_call(tmp_path):
    asked = {"role": "assistant", "content": None, "tool_calls": [{"id": "c1", "type": "function",
             "function": FAILED}]}
    failed = {"role": "tool", "content": "1 failed", "tool_call_id": "c1"}
    ok_call = {"role": "assistant", "content": None, "tool_calls": [{"id": "c2", "type": "function",
               "function": {"name": "read", "arguments": '{"path": "a.py"}'}}]}
    ok = {"role": "tool", "content": "x = 1", "tool_call_id": "c2"}
    base = [{"role": "system", "content": "Work."}, {"role": "user", "content": "Fix a.py."}]
    f = _trace(tmp_path, [
        _request(base),
        {"type": "tool_execution_end", "toolCallId": "c1", "isError": True},
        _request(base + [asked, failed]),
        {"type": "tool_execution_end", "toolCallId": "c2", "isError": False},
        _request(base + [asked, failed, ok_call, ok]),
    ])
    found = situations(f)
    assert len(found) == 1
    assert found[0]["failed"] == FAILED
    assert found[0]["messages"][-1] == failed
    assert found[0]["thinking"] is False


def test_a_situation_says_whether_the_failed_call_repeats_the_one_before(tmp_path):
    def call(cid):
        return {"role": "assistant", "content": None, "tool_calls": [{"id": cid, "type": "function",
                "function": FAILED}]}
    base = [{"role": "system", "content": "Work."}, {"role": "user", "content": "Fix a.py."}]
    once = base + [call("c1"), {"role": "tool", "content": "1 failed", "tool_call_id": "c1"}]
    twice = once + [call("c2"), {"role": "tool", "content": "1 failed", "tool_call_id": "c2"}]
    f = _trace(tmp_path, [
        {"type": "tool_execution_end", "toolCallId": "c1", "isError": True},
        _request(once),
        {"type": "tool_execution_end", "toolCallId": "c2", "isError": True},
        _request(twice),
    ])
    assert [s["looping"] for s in situations(f)] == [False, True]
