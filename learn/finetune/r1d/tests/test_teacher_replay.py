"""Teacher replay: rebuild the workspace's Python files from a conversation and apply a teacher's calls to them."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from teacher_replay import Files  # noqa: E402


def _call(i, name, **args):
    return {"id": f"c{i}", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}


def test_writes_and_edits_rebuild_the_file_and_find_the_break():
    msgs = [{"role": "user", "content": "go"},
            {"role": "assistant", "tool_calls": [_call(1, "write", path="a.py", content="def f():\n    return 1\n")]},
            {"role": "tool", "tool_call_id": "c1", "content": "ok"},
            {"role": "assistant", "tool_calls": [_call(2, "edit", path="./a.py",
                                                       edits=[{"oldText": "return 1", "newText": "return (1"}])]},
            {"role": "tool", "tool_call_id": "c2", "content": "ok"}]
    files = Files.from_messages(msgs)
    assert files.text["a.py"] == "def f():\n    return (1\n"
    assert files.broken() == ["a.py"]
    assert files.apply("edit", {"path": "a.py", "edits": [{"oldText": "(1", "newText": "1"}]}) is None
    assert files.broken() == []


def test_a_read_fills_an_unknown_file_and_a_failed_edit_is_reported():
    msgs = [{"role": "assistant", "tool_calls": [_call(1, "read", path="b.py")]},
            {"role": "tool", "tool_call_id": "c1", "content": "x = [\n"}]
    files = Files.from_messages(msgs)
    assert files.broken() == ["b.py"]
    assert "not found" in files.apply("edit", {"path": "b.py", "edits": [{"oldText": "zzz", "newText": "y"}]})
    assert files.read("b.py") == "x = [\n" and files.read("c.py") is None


def test_a_call_the_server_cannot_parse_ends_the_candidates_turn_as_a_miss(monkeypatch):
    import io
    import urllib.error
    import teacher_replay
    from teacher_replay import Files, live, score

    def refuse(req, timeout=None):
        raise urllib.error.HTTPError(req.full_url, 500, "Internal Server Error", {},
                                     io.BytesIO(b'{"error":{"message":"Failed to parse tool call arguments as JSON"}}'))
    monkeypatch.setattr(teacher_replay.urllib.request, "urlopen", refuse)
    files = Files()
    files.text = {"a.py": "x = (\n"}
    calls = live({"messages": [{"role": "user", "content": "go"}]}, files, "http://x", "m")
    assert calls[0][0] == "server-error" and "parse tool call" in calls[0][1]["message"]
    assert score(files, ["a.py"], calls)[0] is False
