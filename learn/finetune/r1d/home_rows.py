"""Turn graded home episodes (home_run.py output) into DeepSeek-format training rows for the r1d student.

Only a passing episode teaches. Inside one, a step whose call came back with an error is not taught (it stays in
the history, so the next step shows the recovery), and an episode whose final reply runs past REPLY_WORDS is
dropped, since a home assistant on a Pi has to answer short. A thinking-off episode teaches its steps in off mode;
a thinking-on one teaches them in both modes, like build_sft.

    uv run --no-project --with jinja2 --with 'tokenizers<1' python learn/finetune/r1d/home_rows.py \
        out/home-teacher-*.jsonl --tokenizer ~/models/r1d-1.5b/hf-tooltokens-v3 --out r1d/data_home_b1
"""
import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent.parent))
from build_sft import examples  # noqa: E402

REPLY_WORDS = 80
NEEDS_CALL = {"action", "query", "look", "multi"}


def episode_rows(ep):
    why = Counter()
    if not ep["ok"]:
        why["episode-failed"] += 1
        return [], why
    msgs = ep["messages"]
    if ep["kind"] in NEEDS_CALL and not any(m.get("tool_calls") for m in msgs):
        why["no-call-on-a-tool-task"] += 1
        return [], why
    if len((msgs[-1].get("content") or "").split()) > REPLY_WORDS:
        why["reply-too-long"] += 1
        return [], why
    scored = [i for i, m in enumerate(msgs) if m["role"] == "assistant"]
    failed = set()
    for i in scored:
        results = [m for m in msgs[i + 1:] if m["role"] == "tool"][:len(msgs[i].get("tool_calls") or [])]
        if any('"error"' in (r.get("content") or "") for r in results):
            failed.add(i)
    why["errored-step-skipped"] += len(failed)
    modes = ("on", "off") if ep["thinking"] == "on" else ("off",)
    rows = [{"prompt": ex["prompt"], "completion": ex["completion"], "mode": ex["mode"], "step": ex["step"]}
            for ex in examples(msgs, scored, ep["tools"], failed, modes=modes)]
    why["ok"] += len(rows)
    return rows, why


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("episodes", nargs="+")
    ap.add_argument("--tokenizer", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--valid-share", type=float, default=0.1)
    a = ap.parse_args()
    from tokenizers import Tokenizer
    from pairs_io import write_pairs
    tok = Tokenizer.from_file(str(Path(a.tokenizer).expanduser() / "tokenizer.json"))
    rows, why, seen = {"train": [], "valid": []}, Counter(), set()
    for f in a.episodes:
        for line in open(f):
            ep = json.loads(line)
            key = (ep["seed"], ep["i"], ep["thinking"])
            if key in seen:
                why["duplicate"] += 1
                continue
            seen.add(key)
            got, w = episode_rows(ep)
            why.update(w)
            h = int(hashlib.sha1(f"{ep['seed']}-{ep['i']}".encode()).hexdigest(), 16) % 1000
            split = "valid" if h < a.valid_share * 1000 else "train"
            for r in got:
                n = len(tok.encode(r["prompt"] + r["completion"], add_special_tokens=False).ids)
                rows[split].append({**r, "tokens": n, "phase": f"home-{ep['kind']}:phase", "passed": True,
                                    "src": f"{Path(f).name}#{ep['seed']}-{ep['i']}#{r['step']}#{r['mode']}"})
    print("examples:", dict(why))
    for split, r in rows.items():
        write_pairs(a.out, split, r)
        print(split, len(r), "examples,", sum(x["tokens"] for x in r), "tokens")


if __name__ == "__main__":
    main()
