"""Run home tasks (home_env.make_tasks) against a llama-server chat endpoint and grade each episode.

Used two ways: to measure a student on the held split, and to collect teacher episodes on the train split
(keep only the passing ones). Writes every episode to --out and prints the pass rate per task kind with the
median wall and steps.

    uv run --no-project python learn/finetune/r1d/home_run.py --url http://127.0.0.1:8093 --split held --n 60 \
        --thinking off --out learn/finetune/out/home-held-t12-off.jsonl
"""
import argparse
import base64
import hashlib
import subprocess
import json
import statistics
import sys
import time
import urllib.error
import urllib.request
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from home_env import make_tasks, run_episode  # noqa: E402


AUDIO_DIR = Path(__file__).parent.parent / "out" / "home-audio"


def spoken(text):
    """The request as 16 kHz mono WAV, spoken by macOS `say` and cached by its text."""
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    f = AUDIO_DIR / (hashlib.sha1(text.encode()).hexdigest()[:16] + ".wav")
    if not f.exists():
        subprocess.run(["say", "-o", str(f), "--data-format=LEI16@16000", text], check=True)
    return f.read_bytes()


def asker(url, thinking, model, max_tokens):
    def ask(messages, tools):
        body = {"messages": messages, "tools": tools, "temperature": 0.6, "top_p": 0.95, "max_tokens": max_tokens,
                "chat_template_kwargs": {"enable_thinking": thinking}}
        if model:
            body["model"] = model
        req = urllib.request.Request(url.rstrip("/") + "/v1/chat/completions", json.dumps(body).encode(),
                                     {"Content-Type": "application/json"})
        try:
            r = json.load(urllib.request.urlopen(req, timeout=900))
        except urllib.error.HTTPError as e:
            return {"error": e.read().decode(errors="ignore")[:300]}
        return r["choices"][0]["message"]
    return ask


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--url", default="http://127.0.0.1:8093")
    p.add_argument("--split", default="held")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--n", type=int, default=60)
    p.add_argument("--version", type=int, default=1, help="task set: 1 hand scenes, 2 adds real photos")
    p.add_argument("--audio", action="store_true",
                   help="send each request as speech (macOS say, 16 kHz WAV) instead of text")
    p.add_argument("--skip", type=int, default=0, help="start at this task, to resume a collection")
    p.add_argument("--thinking", choices=["on", "off"], default="off")
    p.add_argument("--model", default="")
    p.add_argument("--max-tokens", type=int, default=4096)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    ask = asker(a.url, a.thinking == "on", a.model, a.max_tokens)
    tasks = make_tasks(a.seed, a.n, a.split, a.version)[a.skip:]
    stats = defaultdict(lambda: [0, 0])
    walls, steps = [], []
    with open(a.out, "a") as out:
        for i, t in enumerate(tasks, a.skip):
            t0 = time.time()
            ep = run_episode(t, ask)
            wall = time.time() - t0
            walls.append(wall)
            steps.append(sum(m["role"] == "assistant" for m in ep["messages"]))
            stats[t["kind"]][0] += ep["ok"]
            stats[t["kind"]][1] += 1
            out.write(json.dumps({"i": i, "split": a.split, "seed": a.seed, "version": a.version, "thinking": a.thinking, "audio": a.audio,
                                  "kind": t["kind"], "template": t["template"], "prompt": t["prompt"],
                                  "ok": ep["ok"], "why": ep["why"], "calls": ep["calls"], "wall": round(wall, 2),
                                  "messages": ep["messages"], "tools": t["tools"]}) + "\n")
            out.flush()
            print(f"{i:4} {t['kind']:7} {'PASS' if ep['ok'] else 'fail'} {wall:6.1f}s {t['prompt'][:50]!r} "
                  f"{ep['why'][:70]}", flush=True)
    ok = sum(v[0] for v in stats.values())
    print(f"TOTAL {ok}/{len(tasks)} | median wall {statistics.median(walls):.1f} s | median steps "
          f"{statistics.median(steps)}")
    for k, (o, n) in sorted(stats.items()):
        print(f"  {k:8} {o}/{n}")


if __name__ == "__main__":
    main()
