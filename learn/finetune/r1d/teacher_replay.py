"""Teacher replay: give a candidate teacher the moments a take-over batch switched at, and score its repair offline.

Each take-over in a batch starts from the conversation the student left: the teacher's first request in the trace.
The Python files are rebuilt from that conversation (writes, edits, reads), the broken ones are those that do not
compile, and the teacher is asked to go on. Its reads are served from the rebuilt files and its edits and writes
applied to them, until it runs bash, answers without a call or uses up its steps. A repair counts when every file that
was broken compiles at that point. The recorded teacher's own calls are scored the same way, so two teachers meet at
the same moments.

    REPLAY_URL=http://192.168.88.99:11484/v1/chat/completions REPLAY_MODEL=qwen3.8-flash-next-iq3_xxs \\
        uv run --no-project python r1d/teacher_replay.py ../../runs/2026-12-10-takeover-broken-b1 mellum out/replay.jsonl
"""
import glob
import json
import os
import posixpath
import sys
import urllib.error
import urllib.request


def _norm(path):
    path = str(path or "")
    if "/workspace/" in path:
        path = path.split("/workspace/", 1)[1]
    return posixpath.normpath(path)


def _args(call):
    try:
        args = json.loads((call.get("function") or {}).get("arguments") or "{}")
    except json.JSONDecodeError:
        return {}
    return args if isinstance(args, dict) else {}


class Files:
    """The workspace's text files as far as a conversation shows them."""

    def __init__(self):
        self.text = {}

    @classmethod
    def from_messages(cls, msgs):
        files, results = cls(), {m.get("tool_call_id"): m for m in msgs if m.get("role") == "tool"}
        for m in msgs:
            for call in m.get("tool_calls") or [] if m.get("role") == "assistant" else []:
                res = results.get(call.get("id"))
                if res is None or res.get("isError"):
                    continue
                name, args = (call.get("function") or {}).get("name"), _args(call)
                if name == "read" and _norm(args.get("path")) not in files.text and not args.get("offset"):
                    files.text[_norm(args.get("path"))] = _content(res)
                elif name in ("write", "edit"):
                    files.apply(name, args)
        return files

    def apply(self, name, args):
        """Apply a write or edit; None when it took, else the error the tool would give."""
        path = _norm(args.get("path"))
        if name == "write":
            self.text[path] = str(args.get("content", ""))
            return None
        if path not in self.text:
            return f"File not found: {path}"
        text = self.text[path]
        edits = args.get("edits") or [{"oldText": args.get("oldText"), "newText": args.get("newText")}]
        for e in edits:
            old, new = str(e.get("oldText") or ""), str(e.get("newText") or "")
            if not old or text.count(old) != 1:
                return f"Could not apply edit to {path}: oldText not found once (found {text.count(old) if old else 0})"
            text = text.replace(old, new, 1)
        self.text[path] = text
        return None

    def read(self, path):
        return self.text.get(_norm(path))

    def broken(self):
        out = []
        for path, text in sorted(self.text.items()):
            if path.endswith(".py"):
                try:
                    compile(text, path, "exec")
                except (SyntaxError, ValueError):
                    out.append(path)
        return out


def _content(msg):
    c = msg.get("content")
    if isinstance(c, list):
        return "".join(p.get("text", "") for p in c if isinstance(p, dict))
    return str(c or "")


def score(files, broken, calls):
    """Apply calls until a bash or a non-file call; (repaired, steps, reads before the first change)."""
    reads, changed, steps = 0, False, 0
    for name, args in calls:
        steps += 1
        if name == "read":
            reads += 0 if changed else 1
        elif name in ("write", "edit"):
            changed = True
            files.apply(name, args)
        else:
            break
    return all(p not in files.broken() for p in broken), steps, reads


def recorded(events, teacher):
    """The recorded teacher's calls after its first request, in order."""
    start = next(e["seq"] for e in events if e.get("type") == "provider_request"
                 and e.get("payload", {}).get("model") == teacher)
    return [(e["toolName"], e.get("input") or {}) for e in events if e.get("type") == "tool_call" and e["seq"] > start]


def live(payload, files, url, model, steps=8):
    """Ask the candidate to go on from the payload; serve its file calls from `files`. Returns its calls."""
    msgs, calls = list(payload["messages"]), []
    body = {k: payload[k] for k in ("tools", "chat_template_kwargs") if k in payload}
    body.update(model=model, stream=False, max_tokens=8192, temperature=0.6, top_p=0.95, top_k=20)
    if os.environ.get("REPLAY_THINKING") in ("on", "off"):
        body["chat_template_kwargs"] = {**body.get("chat_template_kwargs", {}),
                                        "enable_thinking": os.environ["REPLAY_THINKING"] == "on"}
    for _ in range(steps):
        req = urllib.request.Request(url, json.dumps({**body, "messages": msgs}).encode(),
                                     {"Content-Type": "application/json"})
        try:
            msg = json.load(urllib.request.urlopen(req, timeout=600))["choices"][0]["message"]
        except urllib.error.HTTPError as e:
            # llama-server answers 500 when the model's own tool call is not JSON: in a live session that call fails
            # too, so it ends the candidate's turn as a miss
            calls.append(("server-error", {"message": e.read().decode(errors="ignore")[:300]}))
            return calls
        msgs.append({k: v for k, v in msg.items() if k in ("role", "content", "reasoning_content", "tool_calls") and v})
        if not msg.get("tool_calls"):
            return calls
        for call in msg["tool_calls"]:
            name, args = call["function"]["name"], _args(call)
            calls.append((name, args))
            if name == "read":
                text = files.read(args.get("path"))
                out = text if text is not None else f"ENOENT: {args.get('path')}"
            elif name in ("write", "edit"):
                err = files.apply(name, args)
                out = err or f"Successfully wrote {args.get('path')}"
            else:
                return calls
            msgs.append({"role": "tool", "tool_call_id": call.get("id"), "content": out})
    return calls


def main():
    root, teacher, out = sys.argv[1], sys.argv[2], sys.argv[3]
    url = os.environ.get("REPLAY_URL", "http://192.168.88.99:11484/v1/chat/completions")
    model = os.environ.get("REPLAY_MODEL", "qwen3.8-flash-next-iq3_xxs")
    limit = int(os.environ.get("REPLAY_LIMIT", "0")) or None
    rows = []
    only = os.environ.get("REPLAY_ONLY", "")
    for trace in sorted(glob.glob(f"{root}/*/*/trace.jsonl")):
        if only not in trace:
            continue
        events = [json.loads(x) for x in open(trace) if x.strip()]
        first = next((e for e in events if e.get("type") == "provider_request"
                      and e.get("payload", {}).get("model") == teacher), None)
        if first is None:
            continue
        files = Files.from_messages(first["payload"]["messages"])
        broken = files.broken()
        if not broken:
            continue
        snapshot = dict(files.text)
        rec = score(files, broken, recorded(events, teacher))
        files.text = dict(snapshot)
        calls = live(first["payload"], files, url, model)
        files.text = dict(snapshot)
        cand = score(files, broken, calls)
        row = {"run": "/".join(trace.split("/")[-3:-1]), "broken": broken,
               "recorded": dict(zip(("repaired", "steps", "reads_first"), rec)),
               "candidate": dict(zip(("repaired", "steps", "reads_first"), cand)),
               "candidate_calls": [n for n, _ in calls]}
        rows.append(row)
        print(json.dumps(row), flush=True)
        if limit and len(rows) >= limit:
            break
    with open(out, "w") as f:
        f.writelines(json.dumps(r) + "\n" for r in rows)
    for who in ("recorded", "candidate"):
        print(who, "repaired", sum(r[who]["repaired"] for r in rows), "of", len(rows),
              "| reads before the first change:", sum(r[who]["reads_first"] for r in rows))


if __name__ == "__main__":
    main()
