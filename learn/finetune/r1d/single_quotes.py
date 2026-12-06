"""Rewrite the teacher's double-quoted Python strings to single quotes, in the code its write calls hold.

The 1.5B breaks strings it writes through a JSON tool call: an empty string collapses to one quote, and a message
holding double quotes goes into a double-quoted string unescaped. A single-quoted string needs no JSON escape, so
the theory under test is that rows written in single quotes teach the student a string it can get right.

The code of `.py` `write` calls and the new text of `.py` edits is rewritten, in the prompt's history and the
completion alike. An edit's old text has to match the file the student read, so it and the read results stay. A string is switched when it is a
plain double-quoted literal (not a docstring, not an f-string) holding no single quote. The rewrite is kept only
when the file parses to the same tree, so the code's meaning never changes.

    uv run python r1d/single_quotes.py r1d/data_clauses_b1 r1d/data_clauses_b1_sq
"""
import ast
import io
import json
import re
import sys
import textwrap
import tokenize
from pathlib import Path

CALL = re.compile(r"(<｜tool▁sep｜>(write|edit)\n```json\n)(.*?)(\n```<｜tool▁call▁end｜>)", re.S)
ESCAPED_DQ = re.compile(r'(?<!\\)((?:\\\\)*)\\"')


def _switch(token: str) -> str:
    prefix = re.match(r"[rRbBuU]*", token).group(0)
    body = token[len(prefix):]
    if body.startswith('"""') or not body.startswith('"') or "'" in body[1:-1]:
        return token
    inner = body[1:-1] if "r" in prefix.lower() else ESCAPED_DQ.sub(r'\1"', body[1:-1])
    if "r" in prefix.lower() and '\\"' in inner:
        return token
    return f"{prefix}'{inner}'"


def requote(src: str) -> str:
    """The same code with plain double-quoted strings in single quotes, or `src` when that can't be done safely."""
    try:
        tree = ast.dump(ast.parse(src))
        tokens = list(tokenize.generate_tokens(io.StringIO(src).readline))
    except (SyntaxError, tokenize.TokenError, ValueError):
        return src
    lines = src.splitlines(keepends=True)
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line))
    out, pos = [], 0
    for tok in tokens:
        if tok.type != tokenize.STRING or tok.start[0] != tok.end[0]:
            continue
        start = offsets[tok.start[0] - 1] + tok.start[1]
        new = _switch(tok.string)
        if new != tok.string:
            out.append(src[pos:start])
            out.append(new)
            pos = start + len(tok.string)
    out.append(src[pos:])
    result = "".join(out)
    try:
        return result if ast.dump(ast.parse(result)) == tree else src
    except SyntaxError:
        return src


def _dump_like(raw: str, args: dict) -> str | None:
    for kw in ({}, {"separators": (",", ":")}, {"ensure_ascii": False}, {"separators": (",", ":"), "ensure_ascii": False}):
        if json.dumps(json.loads(raw), **kw) == raw:
            return json.dumps(args, **kw)
    return None


def requote_fragment(src: str) -> str:
    """`requote` for an indented piece of a file, such as an edit's new text: dedent, rewrite, re-indent per line."""
    flat = textwrap.dedent(src)
    new = requote(flat)
    if new == flat:
        return src
    old_lines, flat_lines, new_lines = src.split("\n"), flat.split("\n"), new.split("\n")
    if not len(old_lines) == len(flat_lines) == len(new_lines):
        return src
    return "\n".join(o[: len(o) - len(f)] + n for o, f, n in zip(old_lines, flat_lines, new_lines))


def requote_text(text: str) -> str:
    """`text` with the code of every `.py` write call and edit new text rewritten; an edit's old text, which has to
    match the file, never changes. A call whose JSON can't be re-serialised exactly stays as it was."""
    def one(m: re.Match) -> str:
        try:
            args = json.loads(m.group(3))
        except json.JSONDecodeError:
            return m.group(0)
        if not isinstance(args, dict) or not str(args.get("path", "")).endswith(".py"):
            return m.group(0)
        if m.group(2) == "write":
            if not isinstance(args.get("content"), str):
                return m.group(0)
            new = dict(args, content=requote(args["content"]))
        else:
            edits = args.get("edits")
            if not isinstance(edits, list) or not all(isinstance(e, dict) for e in edits):
                return m.group(0)
            new = dict(args, edits=[dict(e, newText=requote_fragment(e["newText"])) if isinstance(e.get("newText"), str)
                                    else e for e in edits])
        dumped = _dump_like(m.group(3), new)
        return m.group(0) if dumped is None else m.group(1) + dumped + m.group(4)
    return CALL.sub(one, text)


def main(src: str, dst: str) -> None:
    Path(dst).mkdir(parents=True, exist_ok=True)
    changed = total = 0
    for fn in sorted(Path(src).glob("*.jsonl")):
        with open(fn) as fin, open(Path(dst) / fn.name, "w") as fout:
            for line in fin:
                row = json.loads(line)
                new = {k: requote_text(v) if k in ("prompt", "completion") and isinstance(v, str) else v
                       for k, v in row.items()}
                total += 1
                changed += new != row
                fout.write(json.dumps(new, ensure_ascii=line.isascii()) + "\n")
    print(f"{src} -> {dst}: {changed} of {total} rows rewritten")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
