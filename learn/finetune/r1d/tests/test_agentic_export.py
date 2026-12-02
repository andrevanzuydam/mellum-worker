"""Whole passing teacher runs exported as Agentic SFT rows (tools, prompt, completion)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from agentic_export import trajectory  # noqa: E402

WS = "/Users/x/runs/b/suite/20261128T000000Z-suite-abc/workspace"
TOOLS = [{"type": "function", "function": {"name": "bash", "parameters": {"type": "object"}}}]


def _trace(tmp_path, final):
    msgs = [
        {"role": "system", "content": f"Work in {WS}."},
        {"role": "user", "content": "Fix app.py."},
        {"role": "assistant", "content": None, "reasoning": "Run the tests.", "tool_calls": [
            {"id": "t1", "type": "function", "function": {"name": "bash", "arguments": '{"command": "pytest"}'}}]},
        {"role": "tool", "tool_call_id": "t1", "content": f"1 failed in {WS}/tests"},
    ]
    rows = [{"type": "provider_request", "payload": {"messages": msgs[:2], "tools": TOOLS}},
            {"type": "provider_request", "payload": {"messages": msgs, "tools": TOOLS}},
            {"type": "message_end", "message": final}]
    f = tmp_path / "trace.jsonl"
    f.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    return f


FINAL = {"role": "assistant", "content": [{"type": "thinking", "thinking": "All pass."},
                                          {"type": "text", "text": "Fixed app.py."}]}


def test_a_run_becomes_prompt_and_completion_in_the_agentic_shape(tmp_path):
    row = trajectory(_trace(tmp_path, FINAL), WS)
    assert row["tools"] == TOOLS
    assert row["prompt"] == [{"role": "system", "content": "Work in /workspace."},
                             {"role": "user", "content": "Fix app.py."}]
    call, result, last = row["completion"]
    assert call == {"role": "assistant", "reasoning_content": "Run the tests.", "tool_calls": [
        {"id": "t1", "type": "function", "function": {"name": "bash", "arguments": {"command": "pytest"}}}]}
    assert result == {"role": "tool", "tool_call_id": "t1", "content": "1 failed in /workspace/tests"}
    assert last == {"role": "assistant", "reasoning_content": "All pass.", "content": "Fixed app.py."}


def test_a_run_with_a_call_whose_arguments_did_not_parse_is_left_out(tmp_path):
    f = _trace(tmp_path, FINAL)
    text = f.read_text().replace('{\\"command\\": \\"pytest\\"}', '{\\"command\\": \\"pyt')
    f.write_text(text)
    assert trajectory(f, WS) is None
