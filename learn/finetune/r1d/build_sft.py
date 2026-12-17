"""Supervised examples for the 1.5B distill, in DeepSeek's tool-call format (r1d/deepseek_tools.jinja).

Each example is one assistant step from a phase that passed its hidden tests in a recorded Mellum run:
`prompt` is the conversation up to that step, rendered with the template and ending in `<｜Assistant｜><think>\n`;
`completion` is the step's own thinking, `</think>`, its text and its tool calls. History keeps no thinking, as
at inference. A step whose own call failed (a missing file, an edit that matched nothing, a malformed shell
command) is not taught; a red test run is normal work and is kept. Phase 1 stays out (`--exclude 1`): the Easy
screen is phase 1. Validation rows are held out by whole run.

    uv run --no-project --with jinja2 --with tokenizers python r1d/build_sft.py \
        --source ../../runs/<dir> ... --tokenizer ~/models/r1d-1.5b/hf-tooltokens --out r1d/data_sft_v1
"""
import argparse
import collections
import glob
import json
import sys
from pathlib import Path

import jinja2

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
EVAL_TASKS = {d.name for name in ("py-features", "basic-check")
              for d in (HERE.parents[1] / "code" / "suites" / name).iterdir() if d.is_dir()}


def held_out(suite):
    """Never train on these (ADR 0010): the AgentClinic family, the Python eval tasks and the basic coding check."""
    suite = str(suite)
    return suite in ("easy", "medium", "hard") or "agentclinic" in suite or suite in EVAL_TASKS


class Format:
    """How one model's chat template writes a turn, so the same builder serves any model.

    `opener` is what the generation prompt ends with when thinking is on; `history_thinking` says whether earlier
    turns keep their thinking in this template (DeepSeek drops it, Mellum keeps it within a run); `think_open` is
    the part of the thinking wrapper that the completion has to write itself."""

    def __init__(self, name, template, bos, opener, history_thinking, think_open):
        env = jinja2.Environment()
        env.filters["tojson"] = lambda v: json.dumps(v, ensure_ascii=False)
        self.name, self.tpl, self.bos, self.opener = name, env.from_string(template), bos, opener
        self.history_thinking, self.think_open = history_thinking, think_open

    @classmethod
    def load(cls, name, template_path=None):
        if name == "deepseek":
            return cls(name, (HERE / "deepseek_tools.jinja").read_text(), "<｜begin▁of▁sentence｜>",
                       "<｜Assistant｜>", False, "")
        if name == "mellum":
            return cls(name, Path(template_path).read_text(), "", "<|im_start|>assistant\n", True, "<think>\n")
        raise ValueError(name)

    def render(self, messages, tools, gen=False, thinking=True):
        return self.tpl.render(messages=messages, tools=tools, add_generation_prompt=gen, bos_token=self.bos,
                               enable_thinking=thinking)


DEEPSEEK = Format.load("deepseek")
BOS = DEEPSEEK.bos


def render(messages, tools, gen=False, thinking=True):
    return DEEPSEEK.render(messages, tools, gen, thinking)


def examples(msgs, scored, tools, failed, modes=("on", "off"), fmt=DEEPSEEK):
    """[{step, mode, prompt, completion}] for each scored assistant index not in `failed`, once per thinking mode.

    `on`: the prompt opens thinking and the completion is the step's thinking, `</think>`, then its text and calls.
    `off`: the prompt closes an empty thinking block and the completion is the same text and calls (ADR 0012);
    earlier turns carry no thinking, since none was produced in that mode."""
    out = []
    bare = [{k: v for k, v in m.items() if k != "reasoning_content"} for m in msgs]
    for i in scored:
        if i in failed:
            continue
        thinking = (msgs[i].get("reasoning_content") or "").strip()
        for mode in modes:
            hist = msgs if (mode == "on" and fmt.history_thinking) else bare
            before = fmt.render(hist[:i], tools, gen=True)  # ends with the turn opener (and, for DeepSeek, its mode)
            whole = fmt.render(hist[:i] + [bare[i]], tools)
            head = fmt.render(hist[:i], tools)
            assert whole.startswith(head + fmt.opener), "template is not prefix-stable"
            tail = whole[len(head) + len(fmt.opener):]
            if mode == "on":
                prompt = before
                completion = f"{fmt.think_open}{thinking}\n</think>\n\n{tail}"
            else:
                prompt = fmt.render(hist[:i], tools, gen=True, thinking=False)
                completion = tail
            out.append({"step": i, "mode": mode, "prompt": prompt, "completion": completion})
    return out


def takeover_run_ok(run):
    """A take-over run teaches only when the whole run passed: hidden tests and the quality checks (lint,
    complexity). Passing tests with a lint or complexity failure is not accurate enough code to copy."""
    return bool(run.get("passed") and run.get("tests_passed") and run.get("quality_ok"))


def switch_point(events, teacher):
    """How many assistant turns the student made before the teacher's first request; None if it never took over."""
    for e in events:
        if e.get("type") == "provider_request" and e.get("payload", {}).get("model") == teacher:
            return sum(1 for m in e["payload"].get("messages", []) if m.get("role") == "assistant")
    return None


def teacher_steps(msgs, scored, students):
    """The scored assistant indices after the first `students` assistant turns: the teacher's own steps."""
    ast = [i for i, m in enumerate(msgs) if m["role"] == "assistant"]
    return [i for i in scored if ast.index(i) >= students]


def writes_bad_python(msg):
    """True when the step writes a .py file whose content does not parse: a call that ran is not yet right code."""
    for call in msg.get("tool_calls") or []:
        fn = call.get("function", {})
        if fn.get("name") != "write":
            continue
        try:
            args = json.loads(fn.get("arguments") or "{}")
        except json.JSONDecodeError:
            return True
        if str(args.get("path", "")).endswith(".py"):
            try:
                compile(str(args.get("content", "")), args["path"], "exec")
            except SyntaxError:
                return True
    return False


def calls_with_no_arguments(msg):
    """True when the step makes a call with no arguments: Pi rejected its JSON before it ran, so it is not a call to copy."""
    for call in msg.get("tool_calls") or []:
        raw = (call.get("function") or {}).get("arguments")
        try:
            if not json.loads(raw or "{}"):
                return True
        except json.JSONDecodeError:
            return True
    return False


def _calls(msg):
    """[(name, args)] for a step's tool calls; args is {} when its JSON does not parse."""
    out = []
    for call in msg.get("tool_calls") or []:
        fn = call.get("function") or {}
        try:
            args = json.loads(fn.get("arguments") or "{}")
        except json.JSONDecodeError:
            args = {}
        out.append((fn.get("name"), args if isinstance(args, dict) else {}))
    return out


def drop_repeat_reads(msgs, scored, failed):
    """Cut each taught step that only reads files already in the context (written or read earlier), with its results.

    The step after it then follows the result the read came after, so a red test leads straight to the edit (t10
    learned "read after red" from these steps and loops on reads). Returns (msgs, scored, failed, dropped), with the
    indices moved to the shorter conversation."""
    import os
    seen, cut, taught = set(), set(), set(scored)
    for i, m in enumerate(msgs):
        if m["role"] != "assistant":
            continue
        calls = _calls(m)
        read = [os.path.normpath(str(a.get("path", ""))) for n, a in calls if n == "read"]
        if i in taught and calls and len(read) == len(calls) and all(p in seen for p in read):
            cut.add(i)
            j = i + 1
            while j < len(msgs) and msgs[j]["role"] == "tool":
                cut.add(j)
                j += 1
        seen.update(os.path.normpath(str(a.get("path", ""))) for n, a in calls if n in ("read", "write"))
    if not cut:
        return msgs, list(scored), set(failed), 0
    new = {}
    for i in range(len(msgs)):
        if i not in cut:
            new[i] = len(new)
    out = [m for i, m in enumerate(msgs) if i not in cut]
    return (out, [new[i] for i in scored if i in new], {new[i] for i in failed if i in new},
            sum(1 for i in cut if msgs[i]["role"] == "assistant"))


def teacher_loops(msgs, scored, cap=3):
    """True when a taught step makes the same call `cap` times with no write or edit between: a loop, not work.

    The b2 teacher ran one command up to 586 times in a row and some of those runs still passed; one row from such
    a run teaches the loop, so the whole run is skipped (takeover.ts ends a live session at the same cap)."""
    counts, taught = {}, set(scored)
    for i, m in enumerate(msgs):
        if m["role"] != "assistant":
            continue
        for name, args in _calls(m):
            if name in ("write", "edit"):
                counts.clear()
                continue
            if i not in taught:
                continue
            key = (name, json.dumps(args, sort_keys=True))
            counts[key] = counts.get(key, 0) + 1
            if counts[key] >= cap:
                return True
    return False


def _bad_call(err):
    from pathology_pairs import shell_shape
    name, is_error, text = err
    return is_error and (name != "bash" or shell_shape(text) is not None)


def main():
    from tokenizers import Tokenizer
    from pairs_io import write_pairs
    from phase_pairs import best_outcomes, grader_seen, phase_outcomes, render_segment, segment_trace
    from pathology_pairs import with_regressions

    ap = argparse.ArgumentParser()
    ap.add_argument("--source", action="append", default=[])
    ap.add_argument("--source-all-phases", action="append", default=[])
    ap.add_argument("--exclude", type=int, action="append", default=[1])
    ap.add_argument("--tokenizer", required=True)
    ap.add_argument("--format", choices=["deepseek", "mellum"], default="deepseek",
                    help="whose chat template the examples are written in")
    ap.add_argument("--template", help="the chat template file (needed for --format mellum)")
    ap.add_argument("--budget", type=int, default=24576, help="max tokens per example; longer ones are dropped")
    ap.add_argument("--valid-every", type=int, default=10, help="every Nth run goes to validation")
    ap.add_argument("--cap", choices=["none", "head-tail"], default="none",
                    help="none: keep tool results as the harness recorded them (teacher runs are already trimmed by "
                         "context/trim-tool-output); head-tail: the old 400+200 cut, kept only to rebuild v1")
    ap.add_argument("--head", type=int, default=400)
    ap.add_argument("--tail", type=int, default=200)
    ap.add_argument("--all-runs", action="store_true",
                    help="also teach successful steps from phases that failed their hidden tests (ADR 0010)")
    ap.add_argument("--teacher", help="take-over runs: teach only this model's steps after it took over from the student "
                                      "(learn/finetune/r1d/takeover.ts); runs it never took over are skipped")
    ap.add_argument("--drop-repeat-reads", action="store_true",
                    help="cut taught steps that only re-read files already in the context, so the step after a red "
                         "test is the repair (drop_repeat_reads)")
    ap.add_argument("--modes", default="on,off",
                    help="thinking modes to write each step in; off alone for a teacher that answered with thinking off")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    out = Path(args.out)
    if out.exists():
        raise SystemExit(f"{out} exists: build into a new folder")
    tok = Tokenizer.from_file(str(Path(args.tokenizer).expanduser() / "tokenizer.json"))
    fmt = Format.load(args.format, args.template)

    def cap(text):
        if args.cap == "none":
            return text
        if len(text) <= args.head + args.tail + 40:
            return text
        return text[:args.head] + f"\n...[{len(text) - args.head - args.tail} chars elided]...\n" + text[-args.tail:]

    why, rows, n_runs = collections.Counter(), {"train": [], "valid": []}, 0
    for root, keep_all in [(r, False) for r in args.source] + [(r, True) for r in args.source_all_phases]:
        for f in sorted(glob.glob(f"{root}/**/run.json", recursive=True)):
            run, trace = json.load(open(f)), Path(f).with_name("trace.jsonl")
            if held_out(run.get("suite")):
                why["held-out-suite"] += 1
                continue
            if run.get("contaminated") and trace.is_file():
                canary_file = HERE.parents[1] / "code" / "suites" / str(run.get("suite")) / "grader" / "canary"
                canary = canary_file.read_text().strip() if canary_file.is_file() else None
                if not grader_seen(trace.read_text(errors="ignore"), run.get("suite"), canary):
                    run = {**run, "contaminated": False}
            outcome = phase_outcomes(run)
            if run.get("contaminated") or not trace.is_file() or (not outcome and not args.all_runs):
                why["contaminated-no-trace-or-grade"] += 1
                continue
            if args.teacher and not takeover_run_ok(run):
                why["takeover-run-not-passed"] += 1
                continue
            events = [json.loads(x) for x in open(trace) if x.strip()]
            students = switch_point(events, args.teacher) if args.teacher else 0
            if students is None:
                why["no-takeover"] += 1
                continue
            segs = segment_trace(events)
            pg, pr = Path(f).with_name("phase_grades.json"), Path(f).with_name("phase_regressions.json")
            outcome = best_outcomes(outcome, json.loads(pg.read_text()) if pg.is_file() else None, reached=len(segs))
            outcome = with_regressions(outcome, json.loads(pr.read_text()) if pr.is_file() else None)
            n_runs += 1
            split = "valid" if n_runs % args.valid_every == 0 else "train"
            for seg in segs:
                p = seg["phase"]
                if (not keep_all and p in args.exclude) or (not outcome.get(p) and not args.all_runs):
                    continue
                rendered = render_segment(seg, cap=cap)
                if rendered is None:
                    why["misaligned"] += 1
                    continue
                msgs, scored = rendered
                ast, n_acts = [i for i, m in enumerate(msgs) if m["role"] == "assistant"], len(seg["acts"])
                act_of = {ast[-j]: n_acts - j for j in range(1, len(ast) + 1)}
                if args.teacher:
                    why["student-step-not-taught"] += len(scored) - len(teacher_steps(msgs, scored, students))
                    scored = teacher_steps(msgs, scored, students)
                if args.teacher and teacher_loops(msgs, scored):
                    why["teacher-loop-run-skipped"] += 1
                    continue
                failed = {i for i in scored if any(_bad_call(e) for e in (seg.get("errs") or {}).get(act_of[i], []))}
                why["failed-step-skipped"] += len(failed)
                bad_py = {i for i in scored if i not in failed and writes_bad_python(msgs[i])}
                why["bad-python-skipped"] += len(bad_py)
                failed |= bad_py
                no_args = {i for i in scored if i not in failed and calls_with_no_arguments(msgs[i])}
                why["no-arguments-skipped"] += len(no_args)
                failed |= no_args
                if args.drop_repeat_reads:
                    msgs, scored, failed, dropped = drop_repeat_reads(msgs, scored, failed)
                    why["repeat-read-cut"] += dropped
                for ex in examples(msgs, scored, seg["payload"].get("tools"), failed,
                                   modes=tuple(args.modes.split(",")), fmt=fmt):
                    n = len(tok.encode(ex["prompt"] + ex["completion"], add_special_tokens=False).ids)
                    if n > args.budget:
                        why["over-budget"] += 1
                        continue
                    rows[split].append({"prompt": ex["prompt"], "completion": ex["completion"], "tokens": n,
                                        "phase": f"{run.get('suite')}:p{p}", "passed": bool(outcome.get(p)), "mode": ex["mode"],
                                        "src": f"{Path(f).parent.name}#p{p}#{ex['step']}#{ex['mode']}"})
                    why["ok"] += 1
    print("examples:", dict(why))
    for split, r in rows.items():
        write_pairs(out, split, r)
        print(split, len(r), "examples,", sum(x["tokens"] for x in r), "tokens")


if __name__ == "__main__":
    main()
