"""Synthetic repair rows: the teacher's own passing runs with one string broken the way the student breaks them.

The t9 census (research note, 2026-12-10) found a file that does not parse in 65 of 117 failed sessions, mostly a
string broken in transit through a write or edit call. The take-over batch collects the teacher's repair of the
student's own breaks; these rows add a few more, built from teacher runs that passed. At a step where the teacher
writes or edits a .py file and then runs pytest, one line of the new text is broken by a kind seen in the census.
The pytest output is the real output of that command, run on a copy of the run's final workspace with the broken
line in it. The taught step is the edit that puts the line back. The thinking for that step is a fixed sentence,
so the rows are synthetic and their SOURCE.md says so.

    uv run --no-project --with jinja2 --with tokenizers --with pytest python r1d/synth_breaks.py \
        --source ../../runs/2026-12-05-teacher-clauses --tokenizer ~/models/r1d-1.5b/hf-tooltokens-v3 \
        --max 150 --out r1d/data_synth_breaks_b1
"""
import argparse
import collections
import glob
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

KINDS = ("doubled-quote", "cut-quote", "json-brace")
# A plain one-line string: a quote, no quote of the same kind or backslash inside, the same quote. No prefix but f.
STRING = re.compile(r"""(?<![\w'"])f?(?P<q>['"])(?:(?!(?P=q)|\\).)*(?P=q)(?!['"])""")


def break_line(line, kind):
    """The line broken by `kind`, or None when it has no plain string to break (json-brace needs none)."""
    if kind == "json-brace":
        return line.rstrip() + "}"
    if '"""' in line or "'''" in line:
        return None
    hits = list(STRING.finditer(line))
    if not hits:
        return None
    end = hits[-1].end()
    if kind == "doubled-quote":
        return line[:end] + hits[-1].group("q") + line[end:]
    if kind == "cut-quote":
        return line[:end - 1] + line[end:]
    raise ValueError(kind)


def string_lines(src):
    """The code lines that hold a plain string literal: no comments, docstrings or blank lines."""
    out = []
    for line in src.splitlines():
        s = line.strip()
        if not s or s.startswith("#") or s.startswith(('"""', "'''")) or '"""' in s or "'''" in s:
            continue
        if STRING.search(line):
            out.append(line)
    return out


def with_break(src, line, kind):
    """(src with the first copy of `line` broken, the broken line); (None, None) if the kind cannot break it."""
    broken = break_line(line, kind)
    if broken is None or line not in src.splitlines():
        return None, None
    lines = src.split("\n")
    lines[lines.index(line)] = broken
    return "\n".join(lines), broken


def fix_call(path, broken, original, call_id):
    """The edit call that puts the broken line back."""
    args = {"path": path, "edits": [{"oldText": broken, "newText": original}]}
    return {"id": call_id, "type": "function", "function": {"name": "edit", "arguments": json.dumps(args)}}


def _call(msg):
    calls = msg.get("tool_calls") or []
    if len(calls) != 1:
        return None, None
    fn = calls[0].get("function", {})
    try:
        return fn.get("name"), json.loads(fn.get("arguments") or "{}")
    except json.JSONDecodeError:
        return None, None


def new_text(name, args):
    """(path, the text this write or edit puts in a .py file), or (None, None)."""
    path = str(args.get("path", ""))
    if not path.endswith(".py"):
        return None, None
    if name == "write":
        return path, str(args.get("content", ""))
    if name == "edit" and args.get("edits"):
        return path, "\n".join(str(e.get("newText", "")) for e in args["edits"])
    return None, None


def pytest_args(command):
    """The arguments after `pytest` in a shell command that runs it, or None."""
    try:
        words = shlex.split(command)
    except ValueError:
        return None
    if "&&" in words or "|" in words or ";" in command or "pytest" not in words:
        return None
    return words[words.index("pytest") + 1:]


def run_pytest(workspace, rel, broken_src, args):
    """Real pytest output on a copy of `workspace` with `rel` replaced by `broken_src`, its paths written back."""
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "workspace"
        shutil.copytree(workspace, copy, ignore=shutil.ignore_patterns(".venv", "__pycache__", ".ruff_cache",
                                                                      ".pytest_cache", "grader_tests"))
        (copy / rel).write_text(broken_src)
        p = subprocess.run([sys.executable, "-m", "pytest", "-p", "no:cacheprovider", *args], cwd=copy,
                           capture_output=True, text=True, timeout=60,
                           env={**os.environ, "PYTHONPATH": str(copy), "PYTHONDONTWRITEBYTECODE": "1"})
        out = (p.stdout + p.stderr).replace(str(copy.resolve()), str(workspace)).replace(str(copy), str(workspace))
        return p.returncode, out


WHAT = {"doubled-quote": "a string with an extra quote", "cut-quote": "a string that is never closed",
        "json-brace": "a stray `}` at its end"}
THOUGHT = "\nThe tests did not run: {path} does not parse ({error}). Line {line} has {what}. Fix that line " \
          "with an edit and run the tests again.\n"


def main():
    from tokenizers import Tokenizer
    from build_sft import examples, held_out, takeover_run_ok
    from pairs_io import write_pairs
    from phase_pairs import render_segment, segment_trace

    ap = argparse.ArgumentParser()
    ap.add_argument("--source", action="append", required=True)
    ap.add_argument("--tokenizer", required=True)
    ap.add_argument("--max", type=int, default=150, help="most breaks (each gives one row per thinking mode)")
    ap.add_argument("--budget", type=int, default=24576)
    ap.add_argument("--valid-every", type=int, default=10)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out)
    if out.exists():
        raise SystemExit(f"{out} exists: build into a new folder")
    tok = Tokenizer.from_file(str(Path(a.tokenizer).expanduser() / "tokenizer.json"))
    why, rows, n = collections.Counter(), {"train": [], "valid": []}, 0
    files = sorted(f for root in a.source for f in glob.glob(f"{root}/**/run.json", recursive=True))
    for f in files:
        if n >= a.max:
            break
        run, trace, ws = json.load(open(f)), Path(f).with_name("trace.jsonl"), Path(f).resolve().with_name("workspace")
        if held_out(run.get("suite")) or not takeover_run_ok(run) or not trace.is_file() or not ws.is_dir():
            why["run-skipped"] += 1
            continue
        events = [json.loads(x) for x in open(trace) if x.strip()]
        done = False
        for seg in segment_trace(events):
            rendered = render_segment(seg)
            if rendered is None or done:
                continue
            msgs, _ = rendered
            for i in range(len(msgs) - 3):
                if msgs[i]["role"] != "assistant" or msgs[i + 2]["role"] != "assistant":
                    continue
                name, args = _call(msgs[i])
                rel, text = new_text(name, args or {})
                nxt, nargs = _call(msgs[i + 2])
                targs = pytest_args(str((nargs or {}).get("command", ""))) if nxt == "bash" else None
                if rel is None or targs is None or not (ws / rel).is_file():
                    continue
                final = (ws / rel).read_text()
                kind = KINDS[n % len(KINDS)]
                line = next((ln for ln in string_lines(text) if ln in final.splitlines()
                             and break_line(ln, kind) is not None), None)
                if line is None:
                    why["no-string-line"] += 1
                    continue
                broken_src, broken = with_break(final, line, kind)
                code, output = run_pytest(ws, rel, broken_src, targs)
                if "SyntaxError" not in output:
                    why["pytest-did-not-show-it"] += 1
                    continue
                err = re.findall(r"^E?\s*(SyntaxError: .+)$", output, re.M)[-1]
                broken_text = text.replace(line, broken, 1)
                if name == "write":
                    bargs = {**args, "content": broken_text}
                else:
                    bargs = {**args, "edits": [{**e, "newText": str(e.get("newText", "")).replace(line, broken, 1)}
                                               for e in args["edits"]]}
                step = {**msgs[i], "tool_calls": [{**msgs[i]["tool_calls"][0], "function": {
                    "name": name, "arguments": json.dumps(bargs)}}]}
                result = {**msgs[i + 3], "content": output.rstrip() + f"\n\n\nCommand exited with code {code}"}
                lineno = broken_src.split("\n").index(broken) + 1
                fix = {"role": "assistant", "content": "",
                       "reasoning_content": THOUGHT.format(path=rel, error=err, line=lineno, what=WHAT[kind]),
                       "tool_calls": [fix_call(rel, broken, line, f"synth-fix-{n}")]}
                hist = msgs[:i] + [step, msgs[i + 1], msgs[i + 2], result, fix]
                n += 1
                split = "valid" if n % a.valid_every == 0 else "train"
                for ex in examples(hist, [len(hist) - 1], seg["payload"].get("tools"), set()):
                    t = len(tok.encode(ex["prompt"] + ex["completion"], add_special_tokens=False).ids)
                    if t > a.budget:
                        why["over-budget"] += 1
                        continue
                    rows[split].append({"prompt": ex["prompt"], "completion": ex["completion"], "tokens": t,
                                        "phase": f"{run.get('suite')}:synth", "passed": True, "mode": ex["mode"],
                                        "src": f"{Path(f).parent.name}#{i}#{kind}#{ex['mode']}"})
                    why[f"ok:{kind}"] += 1
                done = True  # one break per run, so no run's history dominates
                break
    print("examples:", dict(why))
    for split, r in rows.items():
        write_pairs(out, split, r)
        print(split, len(r), "examples,", sum(x["tokens"] for x in r), "tokens")


if __name__ == "__main__":
    main()
