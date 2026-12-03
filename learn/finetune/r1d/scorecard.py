"""Tool-calling scorecard: does the student's next call react to a failed one?

A situation is a real request from a basic-check run whose last message is a failed tool result. The scorecard
sends each frozen situation once to a served model and scores the call that comes back:

- called: it answered with a tool call, not text;
- known_tool: the call names one of the request's tools;
- arguments_ok: its arguments parse as JSON and are not empty;
- changed: it is not the failed call again (same tool, same arguments).

One request a situation, so a model is scored in minutes, not a full coding run. The basic check is never
trained on (`build_sft.held_out`), so its situations are held out too.

    uv run --no-project python learn/finetune/r1d/scorecard.py build OUT.jsonl RUN_DIR [RUN_DIR ...] [--deep | --looping | --long]
    uv run --no-project python learn/finetune/r1d/scorecard.py run SITUATIONS.jsonl RESULTS.jsonl

`run` asks the server on :8091 (SCORE_URL to change it) with the profile's sampling.
"""
import glob
import json
import os
import sys
import urllib.request

URL = os.environ.get("SCORE_URL", "http://127.0.0.1:8091/v1/chat/completions")
PER_SESSION = 2  # failures taken from each run, spread across suites
DEEP_FROM = 10  # `build --deep`: start at the 11th failure, where the live runs start repeating
MAX_CHARS = 80_000  # a request must fit one 32k slot
LONG = (60_000, 110_000)  # `build --long`: the context lengths where live runs repeat most (fits a 32k slot)


def _args(raw):
    try:
        return json.loads(raw or "")
    except json.JSONDecodeError:
        return None


def score(failed, message, tools):
    """Score the reply `message` to a situation whose failed call was `failed` ({name, arguments})."""
    calls = message.get("tool_calls") or []
    if not calls:
        return {"called": False, "known_tool": False, "arguments_ok": False, "changed": False}
    fn = calls[0].get("function") or {}
    names = {(t.get("function") or {}).get("name") for t in tools}
    args = _args(fn.get("arguments"))
    same = fn.get("name") == failed.get("name") and args is not None and args == _args(failed.get("arguments"))
    return {"called": True, "known_tool": fn.get("name") in names,
            "arguments_ok": isinstance(args, dict) and bool(args), "changed": not same}


def situations(trace):
    """The requests in `trace` that answer a failed call, oldest first."""
    rows = [json.loads(x) for x in open(trace) if x.strip()]
    failed_ids = {r.get("toolCallId") for r in rows if r.get("type") == "tool_execution_end" and r.get("isError")}
    out = []
    for r in rows:
        if r.get("type") != "provider_request":
            continue
        p = r.get("payload") or {}
        msgs = p.get("messages") or []
        if len(msgs) < 2 or msgs[-1].get("role") != "tool" or msgs[-1].get("tool_call_id") not in failed_ids:
            continue
        call = next((c for c in (msgs[-2].get("tool_calls") or []) if c.get("id") == msgs[-1]["tool_call_id"]), None)
        if call is None:
            continue
        before = [c["function"] for m in msgs[:-2] if m.get("role") == "assistant" for c in m.get("tool_calls") or []]
        looping = bool(before) and before[-1]["name"] == call["function"]["name"] and \
            _args(before[-1].get("arguments")) == _args(call["function"].get("arguments"))
        out.append({"messages": msgs, "tools": p.get("tools") or [], "failed": call["function"], "looping": looping,
                    "thinking": bool((p.get("chat_template_kwargs") or {}).get("enable_thinking"))})
    return out


def build(out, run_dirs, start=0, looping=False, sizes=(0, MAX_CHARS)):
    n = 0
    with open(out, "w") as f:
        for d in run_dirs:
            for trace in sorted(glob.glob(os.path.join(d, "*", "trace.jsonl"))):
                found = [s for s in situations(trace) if sizes[0] <= len(json.dumps(s["messages"])) <= sizes[1]
                         and (s["looping"] or not looping)]
                for s in found[start:start + PER_SESSION]:
                    s["src"] = os.path.relpath(trace, os.path.dirname(os.path.abspath(out)))
                    f.write(json.dumps(s) + "\n")
                    n += 1
    print(f"{n} situations -> {out}")


def ask(s):
    body = {"model": "r1d", "temperature": 0.6, "top_p": 0.95, "max_tokens": 4096 if s["thinking"] else 1500,
            "tools": s["tools"], "messages": s["messages"],
            "chat_template_kwargs": {"enable_thinking": s["thinking"]}}
    req = urllib.request.Request(URL, json.dumps(body).encode(), {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=600))["choices"][0]["message"]


def run(src, out):
    rows = [json.loads(x) for x in open(src) if x.strip()]
    totals = {}
    with open(out, "w") as f:
        for i, s in enumerate(rows):
            try:
                msg = ask(s)
            except Exception as e:  # a request the server refuses scores as no call
                msg = {"content": f"request failed: {e}"}
            sc = score(s["failed"], msg, s["tools"])
            mode = "on" if s["thinking"] else "off"
            t = totals.setdefault(mode, {"n": 0, **{k: 0 for k in sc}})
            t["n"] += 1
            for k, v in sc.items():
                t[k] += v
            f.write(json.dumps({"i": i, "mode": mode, "score": sc, "reply": msg}) + "\n")
            print(f"{i + 1}/{len(rows)} {mode} {' '.join(k for k, v in sc.items() if v) or 'no call'}", flush=True)
    for mode, t in sorted(totals.items()):
        print(f"thinking {mode}: n {t['n']}  " + "  ".join(f"{k} {t[k]}/{t['n']}" for k in sc))


if __name__ == "__main__":
    if sys.argv[1] == "build":
        flags = {a for a in sys.argv[3:] if a.startswith("--")}
        build(sys.argv[2], [a for a in sys.argv[3:] if a not in flags], start=DEEP_FROM if "--deep" in flags else 0,
              looping="--looping" in flags, sizes=LONG if "--long" in flags else (0, MAX_CHARS))
    else:
        run(sys.argv[2], sys.argv[3])
