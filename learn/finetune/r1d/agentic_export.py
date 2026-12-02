"""Export whole passing teacher runs as Agentic SFT rows: {tools, prompt, completion} plus metadata.

The shape is the multi-turn trajectory format with tool definitions and tool responses: `prompt` is the system
and user messages, `completion` every assistant turn and tool result after them, `reasoning_content` on each
assistant turn, tool-call `arguments` as objects. A run is kept only when it passed its hidden tests and its
quality checks, and it is left out whole if any call's arguments did not parse. The run's workspace path is
written as `/workspace`. Eval suites are never in a teacher batch (`build_sft.held_out`).

    uv run --no-project python learn/finetune/r1d/agentic_export.py OUT.jsonl RUN_BATCH_DIR
"""
import glob
import json
import os
import sys


def _clean(value, workspace):
    if isinstance(value, str):
        return value.replace(workspace, "/workspace")
    if isinstance(value, list):
        return [_clean(v, workspace) for v in value]
    if isinstance(value, dict):
        return {k: _clean(v, workspace) for k, v in value.items()}
    return value


def _text(content):
    if isinstance(content, list):
        return "".join(b.get("text", "") for b in content if b.get("type") == "text")
    return content


def _assistant(m):
    out = {"role": "assistant"}
    if m.get("reasoning"):
        out["reasoning_content"] = m["reasoning"]
    if _text(m.get("content")):
        out["content"] = _text(m["content"])
    if m.get("tool_calls"):
        calls = []
        for c in m["tool_calls"]:
            args = json.loads(c["function"].get("arguments") or "")
            if not isinstance(args, dict) or not args:
                raise ValueError("call without arguments")
            calls.append({"id": c["id"], "type": "function",
                          "function": {"name": c["function"]["name"], "arguments": args}})
        out["tool_calls"] = calls
    return out


def _final(m):
    """Pi's last assistant message (content blocks) in the same shape."""
    blocks = m.get("content") or []
    out = {"role": "assistant"}
    thinking = "".join(b.get("thinking", "") for b in blocks if b.get("type") == "thinking")
    if thinking:
        out["reasoning_content"] = thinking
    if _text(blocks):
        out["content"] = _text(blocks)
    if any(b.get("type") == "toolCall" for b in blocks):
        raise ValueError("run ended on a call")
    return out


def trajectory(trace, workspace):
    """One Agentic SFT row from a run's trace, or None if a call's arguments did not parse."""
    rows = [json.loads(x) for x in open(trace) if x.strip()]
    reqs = [r for r in rows if r.get("type") == "provider_request"]
    finals = [r for r in rows if r.get("type") == "message_end" and (r.get("message") or {}).get("role") == "assistant"]
    if not reqs or not finals:
        return None
    payload = reqs[-1]["payload"]
    msgs = payload["messages"]
    head = 0
    while head < len(msgs) and msgs[head]["role"] in ("system", "user"):
        head += 1
    try:
        completion = []
        for m in msgs[head:]:
            if m["role"] == "assistant":
                completion.append(_assistant(m))
            elif m["role"] == "tool":
                completion.append({"role": "tool", "tool_call_id": m["tool_call_id"], "content": _text(m["content"])})
            else:
                completion.append({"role": m["role"], "content": _text(m["content"])})
        completion.append(_final(finals[-1]["message"]))
    except (ValueError, json.JSONDecodeError):
        return None
    prompt = [{"role": m["role"], "content": _text(m["content"])} for m in msgs[:head]]
    return _clean({"tools": payload.get("tools") or [], "prompt": prompt, "completion": completion}, workspace)


def full_pass(run):
    return bool(run.get("passed") and run.get("tests_passed") and run.get("quality_ok") and not run.get("contaminated"))


def export(out, batch):
    kept = skipped = 0
    with open(out, "w") as f:
        for rj in sorted(glob.glob(os.path.join(batch, "*", "*", "run.json"))):
            run = json.load(open(rj))
            if not full_pass(run):
                continue
            d = os.path.dirname(rj)
            row = trajectory(os.path.join(d, "trace.jsonl"), os.path.join(os.path.abspath(d), "workspace"))
            if row is None:
                skipped += 1
                continue
            row.update({"suite": run.get("suite"), "run": os.path.basename(d), "teacher": run.get("model"),
                        "tests_passed": True, "quality_ok": True})
            f.write(json.dumps(row) + "\n")
            kept += 1
    print(f"{kept} trajectories -> {out}; {skipped} left out (a call whose arguments did not parse)")


if __name__ == "__main__":
    export(sys.argv[1], sys.argv[2])
