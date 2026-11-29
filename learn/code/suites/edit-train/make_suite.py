"""Build edit-train: short editing exercises, each one small real bug in otherwise working code.

Each exercise starts from a tools-train task's finished code (its base with the reference fix laid over it), then
changes one comparison, number, sign or `and`/`or` in one file. A change is kept only when the task's own grader
goes from green to red because of it, so every exercise has a real failing test and a known one-spot fix. The
grader's test file is also placed in `tests/`, so the run starts from a red test it can see. The skill being taught
is the short loop: run the tests, read the failing code, edit it, run them again.

The bugs are mechanical, not taken from any eval suite, and the request wording rotates through four phrasings of
our own so no single phrase becomes the cue. Re-run to rebuild; it overwrites only the e-* folders it owns.

    uv run python learn/code/suites/edit-train/make_suite.py [--per-task 2]
"""
import argparse
import ast
import copy
import json
import os
import random
import shutil
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parent / "tools-train"
# Tasks whose fix is a move or a rename across files: a one-token change there is not the same kind of exercise.
STRUCTURAL = {"tt-import-cycle", "tt-rename-across-modules", "tt-split-module"}

PROMPTS = [
    "The test suite fails. Find the bug in the code and fix it; leave the tests as they are.",
    "`tests/{test}` has a failing test. Fix the code so it passes, without changing the test.",
    "Something in `{file}` broke recently, and the tests in `tests/` show it. Make the smallest fix that turns "
    "them green.",
    "Run the tests, work out why one fails, and fix the code. Don't edit the tests.",
]

CMP = {ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt, ast.Eq: ast.NotEq, ast.NotEq: ast.Eq,
       ast.In: ast.NotIn, ast.NotIn: ast.In, ast.Is: ast.IsNot, ast.IsNot: ast.Is}
BIN = {ast.Add: ast.Sub, ast.Sub: ast.Add}
BOOL = {ast.And: ast.Or, ast.Or: ast.And}


def _change(node):
    """Mutate `node` in place and describe the change, or return None when it is not a mutation point."""
    if isinstance(node, ast.Compare):
        for i, op in enumerate(node.ops):
            if type(op) in CMP:
                node.ops[i] = CMP[type(op)]()
                return f"{type(op).__name__} -> {type(node.ops[i]).__name__}"
    elif isinstance(node, ast.BinOp) and type(node.op) in BIN:
        old = type(node.op)
        node.op = BIN[old]()
        return f"{old.__name__} -> {type(node.op).__name__}"
    elif isinstance(node, ast.BoolOp):
        old = type(node.op)
        node.op = BOOL[old]()
        return f"{old.__name__} -> {type(node.op).__name__}"
    elif isinstance(node, ast.Constant) and type(node.value) is bool:
        node.value = not node.value
        return f"{not node.value} -> {node.value}"
    elif isinstance(node, ast.Constant) and type(node.value) is int:
        node.value += 1
        return f"{node.value - 1} -> {node.value}"
    return None


def _splice(source, node, text):
    """`source` with `node`'s span replaced by `text`; AST column offsets are UTF-8 byte offsets."""
    raw = source.encode()
    starts = [0]
    for line in source.encode().splitlines(keepends=True):
        starts.append(starts[-1] + len(line))
    a = starts[node.lineno - 1] + node.col_offset
    b = starts[node.end_lineno - 1] + node.end_col_offset
    return (raw[:a] + text.encode() + raw[b:]).decode()


def mutants(source):
    """[(description, new_source)]: every single-point change, the rest of the file kept exactly as written."""
    tree = ast.parse(source)
    out = []
    for i, node in enumerate(ast.walk(tree)):
        if not hasattr(node, "lineno"):
            continue
        whole = copy.deepcopy(tree)
        target = list(ast.walk(whole))[i]
        what = _change(target)
        if what is None:
            continue
        expected = ast.dump(whole)
        for text in (ast.unparse(target), f"({ast.unparse(target)})"):
            new = _splice(source, node, text)
            try:
                if ast.dump(ast.parse(new)) == expected:
                    out.append((f"line {node.lineno}: {what}", new))
                    break
            except SyntaxError:
                continue
    return out


def _grader_result(workspace, grader):
    """'green', 'red' (tests ran and some failed) or 'broken' (collection error or crash)."""
    with tempfile.TemporaryDirectory() as tmp:
        ws = Path(tmp) / "ws"
        shutil.copytree(workspace, ws, ignore=shutil.ignore_patterns(".venv", "__pycache__"))
        shutil.copytree(grader, ws / "grader_tests")
        env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"} | {"PYTHONPATH": str(ws)}
        r = subprocess.run(["uv", "run", "--with", "pytest", "pytest", "-q", "grader_tests"], cwd=ws, env=env,
                           capture_output=True, text=True, timeout=300, check=False)
        out = r.stdout + r.stderr
        if r.returncode == 0:
            return "green"
        if r.returncode == 1 and "errors during collection" not in out and " failed" in out:
            return "red"
        return "broken"


def finished_code(task_dir, into):
    """The task's base with its reference fix laid over it; returns the reference .py files (relative paths)."""
    shutil.copytree(task_dir / "base", into)
    ref = task_dir / "fixtures" / "reference"
    files = sorted(p.relative_to(ref) for p in ref.rglob("*.py") if "tests" not in p.parts)
    shutil.copytree(ref, into, dirs_exist_ok=True)
    return files


def build(per_task):
    for old in HERE.glob("e-*"):
        shutil.rmtree(old)
    n = 0
    for task_dir in sorted(SRC.glob("tt-*")):
        if task_dir.name in STRUCTURAL:
            continue
        grader = task_dir / "grader"
        with tempfile.TemporaryDirectory() as tmp:
            done = Path(tmp) / "done"
            files = finished_code(task_dir, done)
            if _grader_result(done, grader) != "green":
                print(task_dir.name, "skipped: the finished code is not green")
                continue
            points = [(f, what, new) for f in files for what, new in mutants((done / f).read_text())]
            random.Random(task_dir.name).shuffle(points)
            kept = 0
            for rel, what, new in points:
                if kept == per_task:
                    break
                trial = Path(tmp) / "trial"
                if trial.exists():
                    shutil.rmtree(trial)
                shutil.copytree(done, trial, ignore=shutil.ignore_patterns(".venv", "__pycache__"))
                (trial / rel).write_text(new)
                if _grader_result(trial, grader) != "red":
                    continue
                kept += 1
                name = f"e-{task_dir.name.removeprefix('tt-')}-{kept}"
                dst = HERE / name
                shutil.copytree(trial, dst / "base")
                test_file = sorted(grader.glob("test_*.py"))[0].name
                visible = test_file if not (dst / "base" / "tests" / test_file).exists() else f"test_check_{test_file[5:]}"
                (dst / "base" / "tests").mkdir(exist_ok=True)
                shutil.copy(grader / test_file, dst / "base" / "tests" / visible)
                shutil.copytree(grader, dst / "grader")
                for meta_file in ("expected.json", "layout.json"):
                    shutil.copy(task_dir / meta_file, dst / meta_file)
                meta = json.loads((task_dir / "task.json").read_text())
                (dst / "task.json").write_text(json.dumps(
                    {**meta, "kind": "fix", "from": task_dir.name, "file": str(rel), "mutation": what}) + "\n")
                (dst / "prompts").mkdir()
                prompt = PROMPTS[n % len(PROMPTS)].format(test=visible, file=rel)
                (dst / "prompts" / "01.md").write_text(prompt + "\n")
                n += 1
                print(name, "|", rel, what)
    print(n, "exercises")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-task", type=int, default=2)
    build(ap.parse_args().per_task)
