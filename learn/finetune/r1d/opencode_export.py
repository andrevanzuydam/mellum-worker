"""OpenCodeReasoning rows as DeepSeek-format training rows for the 1.5B distill.

satyrn-models keeps a copy of nvidia/OpenCodeReasoning (CC-BY-4.0) as neutral chat rows: a problem, a reasoning
`trace` and an answer holding one Python block. Each row goes through `build_sft.examples`, the same rendering
our own runs get: thinking on teaches the trace, `</think>` and the answer; thinking off teaches the answer alone.
A row is skipped when its trace is empty or its Python doesn't parse, and when the rendered row is longer than
`--max-tokens`. Rows are held out for validation by id, so a problem never sits in both splits.

    uv run --no-project --with jinja2 --with tokenizers python r1d/opencode_export.py \\
        ~/datasets/satyrn/opencode-reasoning/sft-max16k-split*.jsonl \\
        --tokenizer ~/models/r1d-1.5b/hf-tooltokens-v3 --out r1d/data_ocr_b1
"""
import argparse
import ast
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from build_sft import examples  # noqa: E402

CODE = re.compile(r"```python\n(.*?)```", re.S)


def convert(row, modes=("on", "off")):
    """The training rows for one OpenCodeReasoning row, or [] when it can't teach a clean answer."""
    trace = (row.get("trace") or "").strip()
    answer = row["completion"][-1]["content"]
    blocks = CODE.findall(answer)
    if not trace or not blocks:
        return []
    try:
        for code in blocks:
            ast.parse(code)
    except SyntaxError:
        return []
    msgs = list(row["prompt"]) + [{"role": "assistant", "content": answer, "reasoning_content": trace}]
    return [{"prompt": ex["prompt"], "completion": ex["completion"], "mode": ex["mode"], "phase": "opencode",
             "passed": True, "src": f"opencode-reasoning#{row['id']}#{ex['mode']}"}
            for ex in examples(msgs, [len(msgs) - 1], None, failed=set(), modes=modes)]


def main():
    from tokenizers import Tokenizer
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--tokenizer", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-tokens", type=int, default=16384)
    ap.add_argument("--valid-percent", type=int, default=5)
    args = ap.parse_args()
    tok = Tokenizer.from_file(str(Path(args.tokenizer).expanduser() / "tokenizer.json"))
    rows, why = {"train": [], "valid": []}, {"no trace or code": 0, "too long": 0}
    for fn in args.files:
        for line in open(fn):
            row = json.loads(line)
            out = convert(row)
            if not out:
                why["no trace or code"] += 1
                continue
            split = "valid" if int(hashlib.sha256(row["id"].encode()).hexdigest(), 16) % 100 < args.valid_percent else "train"
            for r in out:
                r["tokens"] = len(tok.encode(r["prompt"] + r["completion"], add_special_tokens=False).ids)
                if r["tokens"] > args.max_tokens:
                    why["too long"] += 1
                    continue
                rows[split].append(r)
    from pairs_io import write_pairs
    for split, r in rows.items():
        write_pairs(args.out, split, r)  # cut into files under GitHub's size limit
        print(split, len(r), "examples,", sum(x["tokens"] for x in r), "tokens")
    print("skipped:", why)


if __name__ == "__main__":
    main()
