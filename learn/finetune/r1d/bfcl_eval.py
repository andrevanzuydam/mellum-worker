"""BFCL (Berkeley Function Calling Leaderboard) single-turn check, held out from all our training.

Ten categories from BFCL v4 (gorilla repo, commit in out/bfcl/COMMIT): simple_python, multiple, parallel,
parallel_multiple, irrelevance and their live_ versions. A fixed sample per category (--per, default 20, seed 0) is sent once to a
served model with its functions as tools; the reply's calls are checked the AST way, in a simplified form of BFCL's
own checker: same number of calls, each matched (any order) to a ground-truth call by name, with every parameter in
its allowed values, no unknown parameter, and an optional one left out only where "" is allowed. Strings compare
lower-cased with spaces and a few punctuation marks dropped, numbers as numbers. An irrelevance case passes only when
no call comes back. Dots in names become underscores for the API and are mapped back.

    uv run --no-project python learn/finetune/r1d/bfcl_eval.py --url http://127.0.0.1:8091 --out out/bfcl-t12.jsonl
"""
import argparse
import json
import random
import re
import time
import urllib.error
import urllib.request
from collections import defaultdict
from pathlib import Path

DATA = Path(__file__).parent.parent / "out" / "bfcl"
CATS = ["simple_python", "multiple", "parallel", "parallel_multiple", "irrelevance",
        "live_simple", "live_multiple", "live_parallel", "live_parallel_multiple", "live_irrelevance"]
TYPES = {"dict": "object", "float": "number", "tuple": "array", "integer": "integer", "string": "string",
         "boolean": "boolean", "array": "array", "number": "number", "object": "object"}


def _schema(p):
    """BFCL's schema dialect (dict, float, tuple, any) as JSON Schema; property names are left alone."""
    if isinstance(p, list):
        return [_schema(x) for x in p]
    if not isinstance(p, dict):
        return p
    out = {}
    for k, v in p.items():
        if k == "type":
            if isinstance(v, str) and v in TYPES:
                out[k] = TYPES[v]
        elif k == "properties" and isinstance(v, dict):
            out[k] = {name: _schema(sub) for name, sub in v.items()}
        else:
            out[k] = _schema(v) if isinstance(v, (dict, list)) and k != "enum" else v
    return out


def openai_tools(functions):
    tools, names = [], {}
    for f in functions:
        safe = re.sub(r"[^A-Za-z0-9_-]", "_", f["name"])
        names[safe] = f["name"]
        tools.append({"type": "function", "function": {"name": safe, "description": f.get("description", ""),
                                                       "parameters": _schema(f.get("parameters", {}))}})
    return tools, names


def _norm(s):
    return re.sub(r"[ ,./\-_*^'\"]", "", str(s).lower())


def value_ok(got, allowed):
    for a in allowed:
        if isinstance(a, dict):
            if not isinstance(got, dict) or set(got) - set(a):
                continue
            if all((k in got and value_ok(got[k], v)) or (k not in got and "" in v) for k, v in a.items()):
                return True
        elif isinstance(a, list):
            if isinstance(got, list) and len(got) == len(a) and all(value_ok(g, [x]) for g, x in zip(got, a)):
                return True
        elif isinstance(a, bool) or isinstance(got, bool):
            if got == a:
                return True
        elif isinstance(a, (int, float)):
            try:
                if not isinstance(got, (list, dict)) and float(got) == float(a):
                    return True
            except (TypeError, ValueError):
                pass
        elif a == "":
            continue
        elif isinstance(got, str) and _norm(got) == _norm(a):
            return True
    return False


def _one(call, truth, names):
    name, args = call
    (tname, params), = truth.items()
    if names.get(name, name) != tname or not isinstance(args, dict) or set(args) - set(params):
        return False
    return all((k in args and value_ok(args[k], v)) or (k not in args and "" in v) for k, v in params.items())


def calls_match(calls, truths, names):
    if len(calls) != len(truths):
        return False
    left = list(truths)
    for c in calls:
        hit = next((t for t in left if _one(c, t, names)), None)
        if hit is None:
            return False
        left.remove(hit)
    return True


def ask(url, messages, tools, thinking):
    body = {"messages": messages, "tools": tools, "temperature": 0.6, "top_p": 0.95, "max_tokens": 2048,
            "chat_template_kwargs": {"enable_thinking": thinking}}
    req = urllib.request.Request(url.rstrip("/") + "/v1/chat/completions", json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    try:
        return json.load(urllib.request.urlopen(req, timeout=900))["choices"][0]["message"]
    except urllib.error.HTTPError as e:
        return {"error": e.read().decode(errors="ignore")[:300]}


def sample(per, cats=None, seed=0):
    out = []
    for c in cats or CATS:
        rows = [json.loads(l) for l in open(DATA / f"BFCL_v4_{c}.json")]
        ans = {}
        if "irrelevance" not in c:
            ans = {json.loads(l)["id"]: json.loads(l)["ground_truth"]
                   for l in open(DATA / "possible_answer" / f"BFCL_v4_{c}.json")}
        rows = random.Random(seed).sample(rows, min(per, len(rows)))
        out += [(c, r, ans.get(r["id"])) for r in rows]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8091")
    ap.add_argument("--per", type=int, default=20)
    ap.add_argument("--thinking", choices=["on", "off"], default="off")
    ap.add_argument("--seed", type=int, default=0, help="sample seed; 0 is the development sample")
    ap.add_argument("--cats", default="", help="comma-separated categories; default all ten")
    ap.add_argument("--workers", type=int, default=1, help="requests in flight; serve with as many slots")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    stats, t0 = defaultdict(lambda: [0, 0]), time.time()
    cats = [c for c in a.cats.split(",") if c] or None

    def one(item):
        cat, row, truth = item
        tools, names = openai_tools(row["function"])
        msg = ask(a.url, row["question"][0], tools, a.thinking == "on")
        calls = []
        for tc in msg.get("tool_calls") or []:
            try:
                args = json.loads(tc["function"].get("arguments") or "{}")
            except json.JSONDecodeError:
                args = None
            calls.append((tc["function"]["name"], args))
        ok = not calls and "error" not in msg if truth is None else calls_match(calls, truth, names)
        return {"id": row["id"], "cat": cat, "ok": ok, "calls": calls, "truth": truth, "names": names,
                "error": msg.get("error"), "content": (msg.get("content") or "")[:500]}

    from concurrent.futures import ThreadPoolExecutor
    with open(a.out, "w") as out, ThreadPoolExecutor(a.workers) as pool:
        for rec in pool.map(one, sample(a.per, cats, a.seed)):
            stats[rec["cat"]][0] += rec["ok"]
            stats[rec["cat"]][1] += 1
            out.write(json.dumps(rec) + "\n")
            out.flush()
    tot = sum(v[0] for v in stats.values()), sum(v[1] for v in stats.values())
    print(f"BFCL thinking {a.thinking}: {tot[0]}/{tot[1]} in {(time.time() - t0) / 60:.0f} min", flush=True)
    for c in cats or CATS:
        print(f"  {c:24} {stats[c][0]}/{stats[c][1]}", flush=True)


if __name__ == "__main__":
    main()
