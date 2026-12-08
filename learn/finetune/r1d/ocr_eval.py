"""Held-out OpenCodeReasoning check: does the student solve problems like the ones it trained on?

Takes problems from data_ocr_b1's valid split (never trained on), sends each prompt exactly as it was rendered for
training to a llama-server, runs the answer's last ```python block on the statement's own sample inputs and counts a
problem solved when every sample output matches (whitespace aside). Only problems the teacher's own answer solves
are used, and none that accept any valid answer, so a miss is the student's, not the statement's.

    uv run --no-project python r1d/ocr_eval.py --port 8092 --n 100 --modes on,off --out out/ocr-t8.jsonl
"""
import argparse
import hashlib
import json
import random
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HEAD = r"^\s*-*\s*(?:sample\s+)?{}(?:\s*#?\d+)?\s*-*\s*:?\s*$"
INPUT, OUTPUT = re.compile(HEAD.format("input"), re.I), re.compile(HEAD.format("output"), re.I)
EXAMPLES = re.compile(r"^\s*-*\s*(examples?|samples?(\s+(input|tests?))?)\b", re.I)
STOP = re.compile(r"^\s*-*\s*(note|notes|explanation|examples?|constraints|scoring|subtasks?)\b", re.I)
MANY = re.compile(r"(multiple|several|more than one)\s+(possible\s+|valid\s+|correct\s+)?(answers|solutions|"
                  r"arrangements|outputs)|print any|output any|any of them", re.I)


def _block(lines):
    while lines and not lines[0].strip():
        lines = lines[1:]
    while lines and not lines[-1].strip():
        lines = lines[:-1]
    return "\n".join(x.rstrip() for x in lines)


def examples(statement):
    """[(input, output)] from the statement's sample section; [] when it has none."""
    lines = statement.splitlines()
    start = next((i for i, x in enumerate(lines) if EXAMPLES.match(x) or
                  re.match(r"^\s*-*\s*sample\s+input", x, re.I)), None)
    if start is None:
        return []
    pairs, cur, buf = [], None, []
    inp = None
    for x in lines[start:] + ["Note"]:
        if INPUT.match(x) or OUTPUT.match(x) or (cur == "out" and STOP.match(x)) or (
                cur == "in" and STOP.match(x) and not EXAMPLES.match(x)):
            if cur == "in":
                inp = _block(buf)
            elif cur == "out" and inp is not None:
                pairs.append((inp, _block(buf)))
                inp = None
            cur = "in" if INPUT.match(x) else "out" if OUTPUT.match(x) else None
            buf = []
        elif cur:
            buf.append(x)
    return [p for p in pairs if p[1]]


def many_answers(statement):
    return bool(MANY.search(statement))


def same_output(got, want):
    return got.split() == want.split()


def answer_code(text):
    tail = text.split("</think>")[-1]
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", tail, re.S)
    return blocks[-1].strip() if blocks else None


def passes(code, pairs, workdir, timeout=10):
    path = Path(workdir) / f"sol_{hashlib.sha1(code.encode()).hexdigest()[:10]}.py"
    path.write_text(code)
    for inp, want in pairs:
        try:
            r = subprocess.run([sys.executable, "-I", str(path)], input=inp + "\n", capture_output=True, text=True,
                               timeout=timeout, cwd=workdir)
        except subprocess.TimeoutExpired:
            return False
        if r.returncode or not same_output(r.stdout, want):
            return False
    return True


def qualifies(statement, reference, workdir):
    """Gradeable: samples to run, one right answer, and the teacher's own answer passes them."""
    if many_answers(statement):
        return False
    pairs, code = examples(statement), answer_code(reference)
    return bool(pairs) and bool(code) and passes(code, pairs, workdir)


def statement_of(prompt):
    return prompt.split("<｜User｜>", 1)[1].split("<｜Assistant｜>", 1)[0]


def complete(port, prompt, n_predict, seed):
    body = json.dumps({"prompt": prompt, "n_predict": n_predict, "temperature": 0.6, "top_p": 0.95, "seed": seed,
                       "cache_prompt": False}).encode()
    req = urllib.request.Request(f"http://127.0.0.1:{port}/completion", body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=3600) as r:
        d = json.load(r)
    return d["content"], d.get("tokens_predicted", 0), d.get("stop_type", "")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="r1d/data_ocr_b1/valid.phase.01.jsonl")
    ap.add_argument("--port", type=int, default=8092)
    ap.add_argument("--n", type=int, default=100, help="problems, sampled with seed 0 from those that qualify")
    ap.add_argument("--modes", default="on,off")
    ap.add_argument("--parallel", type=int, default=4)
    ap.add_argument("--max-tokens-on", type=int, default=16384)
    ap.add_argument("--max-tokens-off", type=int, default=4096)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    rows = [json.loads(x) for x in open(a.data)]
    by_id = {}
    for r in rows:
        by_id.setdefault(r["src"].split("#")[1], {})[r["mode"]] = r
    work = Path(tempfile.mkdtemp(prefix="ocr-eval-"))
    ids = [pid for pid, modes in sorted(by_id.items())
           if qualifies(statement_of(modes["off"]["prompt"]), modes["off"]["completion"], work)]
    skipped = len(by_id) - len(ids)
    ids = random.Random(0).sample(ids, min(a.n, len(ids)))
    print(f"{len(by_id)} held-out problems, {len(ids)} taken; left out (any-answer, no samples or the teacher fails them): {skipped}", flush=True)

    out = Path(a.out)
    done = {(j["id"], j["mode"]) for j in map(json.loads, out.open())} if out.exists() else set()
    jobs = [(pid, m) for m in a.modes.split(",") for pid in ids if (pid, m) not in done]

    def one(job):
        pid, mode = job
        row = by_id[pid][mode]
        t0 = time.time()
        text, ntok, stop = complete(a.port, row["prompt"], a.max_tokens_on if mode == "on" else a.max_tokens_off,
                                    int(pid[:8], 16) % 100000)
        code = answer_code(text) if mode == "off" else (answer_code(text) if "</think>" in text else None)
        ok = bool(code) and passes(code, examples(statement_of(row["prompt"])), work)
        return {"id": pid, "mode": mode, "solved": ok, "code": code is not None, "tokens": ntok, "stop": stop,
                "seconds": round(time.time() - t0, 1)}

    with out.open("a") as f, ThreadPoolExecutor(a.parallel) as ex:
        for i, rec in enumerate(ex.map(one, jobs), 1):
            f.write(json.dumps(rec) + "\n")
            f.flush()
            print(f"[{i}/{len(jobs)}] {rec['mode']} {rec['id'][:8]} {'SOLVED' if rec['solved'] else 'no'} "
                  f"code={rec['code']} {rec['tokens']} tok {rec['seconds']}s", flush=True)

    recs = [json.loads(x) for x in out.open()]
    for m in a.modes.split(","):
        rs = [r for r in recs if r["mode"] == m]
        print(f"thinking {m}: solved {sum(r['solved'] for r in rs)}/{len(rs)}, with code {sum(r['code'] for r in rs)}, "
              f"hit the token cap {sum(r['stop'] == 'limit' for r in rs)}", flush=True)


if __name__ == "__main__":
    main()
