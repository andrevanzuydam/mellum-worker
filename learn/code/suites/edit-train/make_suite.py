"""Build edit-train: short editing exercises of six kinds, each a real change to otherwise working code.

Each exercise starts from a tools-train task's finished code (its base with the reference fix laid over it):

- inline: one comparison, number, sign, boolean or `and`/`or` changed;
- line: one statement or block dropped from a function;
- import: one import dropped;
- stub: one public function's body replaced by `raise NotImplementedError` (signature and docstring kept), so
  the edit is a whole function;
- rename: the tests use a new name for a public function and the code still has the old one, so the change
  runs across files;
- find: an inline bug with no visible test, and the request is a report made from the failing test's name.

A change is kept only when the task's grader goes from green to red because of it, and, for a rename, when the
renamed code turns it green again. Except for `find`, the grader's test file also sits in `tests/`, so the run
starts from a red test it can see. The changes are mechanical, nothing comes from an eval suite, and each kind
rotates its own request wordings, our own. Re-run to rebuild; it overwrites only the e-* folders it owns.

    uv run python learn/code/suites/edit-train/make_suite.py [--per-kind 1]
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


def _drop_lines(source, first, last):
    lines = source.splitlines(keepends=True)
    return "".join(lines[:first - 1] + lines[last:])


def _is_docstring(stmt):
    return isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant) and isinstance(stmt.value.value, str)


def _functions(tree):
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            yield node


def missing_lines(source):
    """[(description, new_source)]: one statement (simple or a whole block) dropped from a function body."""
    out = []
    for fn in _functions(ast.parse(source)):
        body = [s for s in fn.body if not _is_docstring(s)]
        if len(body) < 2:
            continue
        for stmt in body:
            new = _drop_lines(source, stmt.lineno, stmt.end_lineno)
            try:
                ast.parse(new)
            except SyntaxError:
                continue
            first = source.splitlines()[stmt.lineno - 1].strip()
            out.append((f"line {stmt.lineno}: dropped `{first}`", new))
    return out


def missing_imports(source):
    """[(description, new_source)]: one module-level import removed."""
    out = []
    for stmt in ast.parse(source).body:
        if isinstance(stmt, (ast.Import, ast.ImportFrom)):
            first = source.splitlines()[stmt.lineno - 1].strip()
            out.append((f"line {stmt.lineno}: dropped `{first}`", _drop_lines(source, stmt.lineno, stmt.end_lineno)))
    return out


def stubs(source, most=30):
    """[(function name, new_source)]: one function's body replaced by a stub; signature and docstring kept."""
    out = []
    lines = source.splitlines(keepends=True)
    for fn in _functions(ast.parse(source)):
        body = [s for s in fn.body if not _is_docstring(s)]
        if not body or fn.name.startswith("_"):
            continue
        first, last = body[0].lineno, body[-1].end_lineno
        if last - first + 1 < 2 or last - first + 1 > most:
            continue
        indent = lines[first - 1][:len(lines[first - 1]) - len(lines[first - 1].lstrip())]
        new = "".join(lines[:first - 1]) + f"{indent}raise NotImplementedError\n" + "".join(lines[last:])
        out.append((fn.name, new))
    return out


VERBS = {"count": "tally", "parse": "read", "get": "fetch", "load": "read", "make": "build", "build": "make",
         "compute": "calculate", "format": "render", "render": "format", "read": "load", "write": "save",
         "save": "write", "check": "verify", "validate": "check", "find": "locate", "list": "show",
         "create": "make", "apply": "use", "summarize": "digest", "split": "divide", "merge": "combine",
         "safe": "guarded", "dedupe": "unique", "slugify": "to_slug", "line": "row", "total": "sum_of"}


def new_name(name):
    """A plain new name for a public function, from a verb table; None when no rule applies."""
    if name.startswith("_"):
        return None
    head, _, rest = name.partition("_")
    if head not in VERBS or (not rest and head not in ("slugify", "dedupe")):
        return None
    return VERBS[head] + (f"_{rest}" if rest else "")


def rename(source, old, new):
    """`source` with every NAME token `old`, and every string literal equal to `old`, renamed; nothing else."""
    import io
    import tokenize
    lines = source.splitlines(keepends=True)
    edits = []
    for tok in tokenize.generate_tokens(io.StringIO(source).readline):
        hit = tok.type == tokenize.NAME and tok.string == old
        if tok.type == tokenize.STRING and tok.string[-1] in "\"'" and tok.string[0] in "\"'":
            hit = ast.literal_eval(tok.string) == old
            text = tok.string[0] + new + tok.string[-1]
        else:
            text = new
        if hit:
            edits.append((tok.start, tok.end, text))
    for (r1, c1), (r2, c2), text in reversed(edits):
        lines[r1 - 1] = lines[r1 - 1][:c1] + text + lines[r2 - 1][c2:]
    return "".join(lines)


def report(test_id):
    """A failing test's name as a plain sentence: what used to hold."""
    return test_id.split("::")[-1].removeprefix("test_").replace("_", " ")


def _grader_result(workspace, grader):
    """('green' | 'red' | 'broken', failing test ids): red means the tests ran and some failed; broken means a
    collection error or a crash."""
    with tempfile.TemporaryDirectory() as tmp:
        ws = Path(tmp) / "ws"
        shutil.copytree(workspace, ws, ignore=shutil.ignore_patterns(".venv", "__pycache__"))
        shutil.copytree(grader, ws / "grader_tests")
        env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"} | {"PYTHONPATH": str(ws)}
        r = subprocess.run(["uv", "run", "--with", "pytest", "pytest", "-q", "-rf", "grader_tests"], cwd=ws,
                           env=env, capture_output=True, text=True, timeout=300, check=False)
        out = r.stdout + r.stderr
        failed = [line.split()[1] for line in out.splitlines() if line.startswith("FAILED ")]
        if r.returncode == 0:
            return "green", []
        if r.returncode == 1 and "errors during collection" not in out and failed:
            return "red", failed
        return "broken", failed


def finished_code(task_dir, into):
    """The task's base with its reference fix laid over it; returns the reference .py files (relative paths)."""
    shutil.copytree(task_dir / "base", into)
    ref = task_dir / "fixtures" / "reference"
    files = sorted(p.relative_to(ref) for p in ref.rglob("*.py") if "tests" not in p.parts)
    shutil.copytree(ref, into, dirs_exist_ok=True)
    return files


PROMPT_SETS = {
    "inline": PROMPTS,
    "line": ["A line went missing from `{file}` and a test in `tests/` now fails. Put back what is needed.",
             "The tests fail after a recent change removed some code. Find what is missing and restore it; leave "
             "the tests alone."],
    "import": ["The tests fail with an error that starts in `{file}`. Fix it.",
               "Running the tests shows a failure. Fix the code, not the tests."],
    "stub": ["`{func}` in `{file}` is only a stub. Write it so the tests in `tests/` pass.",
             "Implement `{func}` in `{file}`: its docstring and the tests in `tests/` say what it must do."],
    "find": ["A user reports that this no longer holds: \"{report}\". Find the code responsible and fix it.",
             "Bug report: {report}. That used to work and now does not. Track down the cause and fix it."],
    "rename": ["Rename `{old}` to `{new}` everywhere in the project. The tests already use the new name.",
               "`{old}` should be called `{new}`. Rename it in every file that uses it, then run the tests."],
}
# A visible copy of the grader's test goes in tests/ for every kind but `find`, where the run starts from a report.
VISIBLE = {"inline", "line", "import", "stub", "rename"}


def _candidates(done, files, grader_dir):
    """(kind, description, {rel: start text}, {rel: solution text}, grader {name: text}, prompt fields), lazily."""
    grader = {g.name: g.read_text() for g in sorted(grader_dir.glob("*.py"))}
    for rel in files:
        src = (done / rel).read_text()
        for what, new in mutants(src):
            yield "inline", what, {rel: new}, {}, grader, {"file": rel}
            yield "find", what, {rel: new}, {}, grader, {"file": rel}
        for what, new in missing_lines(src):
            yield "line", what, {rel: new}, {}, grader, {"file": rel}
        for what, new in missing_imports(src):
            yield "import", what, {rel: new}, {}, grader, {"file": rel}
        for func, new in stubs(src):
            yield "stub", f"stubbed {func}", {rel: new}, {}, grader, {"file": rel, "func": func}
        for fn in ast.parse(src).body:
            name = getattr(fn, "name", "")
            renamed = new_name(name) if isinstance(fn, ast.FunctionDef) else None
            if not renamed or not any(name in g for g in grader.values()):
                continue
            code = [p.relative_to(done) for p in done.rglob("*.py") if ".venv" not in p.parts]
            tests = {p: rename((done / p).read_text(), name, renamed) for p in code if p.parts[0] == "tests"}
            solution = {p: rename((done / p).read_text(), name, renamed) for p in code if p.parts[0] != "tests"}
            yield ("rename", f"{name} -> {renamed}", tests, {**solution, **tests},
                   {k: rename(v, name, renamed) for k, v in grader.items()}, {"old": name, "new": renamed})


def _overlay(base, into, texts):
    if into.exists():
        shutil.rmtree(into)
    shutil.copytree(base, into, ignore=shutil.ignore_patterns(".venv", "__pycache__"))
    for rel, text in texts.items():
        (into / rel).write_text(text)


def _write_grader(into, grader):
    into.mkdir(parents=True, exist_ok=True)
    for name, text in grader.items():
        (into / name).write_text(text)


def build(per_kind):
    for old in HERE.glob("e-*"):
        shutil.rmtree(old)
    turn = {k: 0 for k in PROMPT_SETS}
    total = 0
    for task_dir in sorted(SRC.glob("tt-*")):
        if task_dir.name in STRUCTURAL:
            continue
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            done = tmp / "done"
            files = finished_code(task_dir, done)
            if _grader_result(done, task_dir / "grader")[0] != "green":
                print(task_dir.name, "skipped: the finished code is not green")
                continue
            cands = list(_candidates(done, files, task_dir / "grader"))
            random.Random(task_dir.name).shuffle(cands)
            kept, bugs = {k: 0 for k in PROMPT_SETS}, set()
            for kind, what, start, solution, grader, fields in cands:
                bug = (what, tuple(start))
                if kept[kind] == per_kind or bug in bugs:
                    continue  # never the same change twice, e.g. once as a visible test and once as a report
                gdir = tmp / "grader"
                if gdir.exists():
                    shutil.rmtree(gdir)
                _write_grader(gdir, grader)
                _overlay(done, tmp / "start", start)
                status, failed = _grader_result(tmp / "start", gdir)
                if status == "green" or (kind in ("inline", "line", "stub", "find") and status != "red"):
                    continue
                if solution:
                    _overlay(done, tmp / "solution", solution)
                    if _grader_result(tmp / "solution", gdir)[0] != "green":
                        continue
                bugs.add(bug)
                kept[kind] += 1
                name = f"e-{task_dir.name.removeprefix('tt-')}-{kind}-{kept[kind]}"
                dst = HERE / name
                shutil.copytree(tmp / "start", dst / "base")
                fields = {**fields, "report": report(failed[0]) if failed else ""}
                if kind in VISIBLE:
                    test_file = sorted(grader)[0]
                    visible = test_file if not (dst / "base" / "tests" / test_file).exists() else \
                        f"test_check_{test_file[5:]}"
                    (dst / "base" / "tests").mkdir(exist_ok=True)
                    (dst / "base" / "tests" / visible).write_text(grader[test_file])
                    fields["test"] = visible
                _write_grader(dst / "grader", grader)
                for meta_file in ("expected.json", "layout.json"):
                    shutil.copy(task_dir / meta_file, dst / meta_file)
                meta = json.loads((task_dir / "task.json").read_text())
                (dst / "task.json").write_text(json.dumps({**meta, "kind": "fix", "exercise": kind,
                                                           "from": task_dir.name, "change": what}) + "\n")
                prompts = PROMPT_SETS[kind]
                (dst / "prompts").mkdir()
                (dst / "prompts" / "01.md").write_text(
                    prompts[turn[kind] % len(prompts)].format(**{k: str(v) for k, v in fields.items()}) + "\n")
                turn[kind] += 1
                total += 1
                print(name, "|", what)
    print(total, "exercises:", {k: v for k, v in turn.items()})


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-kind", type=int, default=1, help="exercises of each kind per source task")
    build(ap.parse_args().per_kind)
