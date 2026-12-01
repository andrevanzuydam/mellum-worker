"""Edit probe: after the model has read a file, ask for one small change and check its edit's oldText matches.

The file comes back in a `read` result, as Pi shows it; the model must quote part of it in `edit`, through a JSON
string. Files differ in what the quoted text needs: plain code, docstrings, regex backslashes, escapes inside string
literals, and blank lines. Each edit is scored on whether every oldText is found once in the file, and the result
parses. Pi's own `read` and `edit` schemas; thinking off (PROBE_THINKING=on for on); sampling from PROBE_SAMPLING.

    PROBE_URL=... PROBE_MODEL=... PROBE_SAMPLING='{"temperature": 1.0}' uv run --no-project python r1d/edit_probe.py 20
"""
import ast
import json
import os
import sys
import urllib.request

URL = os.environ.get("PROBE_URL", "http://127.0.0.1:8091/v1/chat/completions")
MODEL = os.environ.get("PROBE_MODEL", "r1d")
SAMPLING = json.loads(os.environ.get("PROBE_SAMPLING", '{"temperature": 0.6, "top_p": 0.95}'))
THINKING = os.environ.get("PROBE_THINKING", "off") == "on"
N = int(sys.argv[1]) if len(sys.argv) > 1 else 10
TOOLS = [
    {"type": "function", "function": {
        "name": "read", "description": "Read the contents of a file.",
        "parameters": {"type": "object", "required": ["path"], "properties": {
            "path": {"type": "string", "description": "Path to the file to read (relative or absolute)"}}}}},
    {"type": "function", "function": {
        "name": "edit", "description": "Edit a single file using exact text replacement. Every edits[].oldText must "
        "match a unique, non-overlapping region of the original file.",
        "parameters": {"type": "object", "required": ["path", "edits"], "properties": {
            "path": {"type": "string", "description": "Path to the file to edit (relative or absolute)"},
            "edits": {"type": "array", "items": {"type": "object", "required": ["oldText", "newText"], "properties": {
                "oldText": {"type": "string", "description": "Exact text for one targeted replacement. It must be "
                            "unique in the original file."},
                "newText": {"type": "string", "description": "Replacement text for this targeted edit."}}},
                "description": "One or more targeted replacements."}}}}},
]
FILES = {
    "plain": ("calc.py", '''def area(width, height):
    return width * height


def perimeter(width, height):
    return 2 * (width + height)
''', "In calc.py, make perimeter return 2 * width + 2 * height instead."),
    "docstring": ("shapes.py", '''"""Shape helpers."""


def area(width, height):
    """Return the area of a rectangle."""
    return width * height


def perimeter(width, height):
    """Return the perimeter of a rectangle."""
    return 2 * (width + height)
''', "In shapes.py, change the docstring of perimeter to say: Return the distance around a rectangle."),
    "regex": ("fill.py", r'''import re

PLACEHOLDER = re.compile(r"\{(\w+)\}")
NUMBER = re.compile(r"^\d+\.\d+$")


def fill(template, values):
    return PLACEHOLDER.sub(lambda m: str(values[m.group(1)]), template)
''', "In fill.py, change NUMBER so the part after the dot is optional: r\"^\\d+(\\.\\d+)?$\"."),
    "string escapes": ("report.py", r'''def header(title):
    return "== " + title + " ==\n"


def row(name, value):
    return name + "\t" + str(value) + "\n"


def quoted(text):
    return 'He said "' + text + '"'
''', "In report.py, make row separate the name and value with \": \" instead of a tab."),
    "blank lines": ("steps.py", '''import sys


def first():
    return 1


def second():
    return 2


def main():
    print(first() + second())
''', "In steps.py, remove the function second and make main print first() + 2."),
}


def ask(path, content, request):
    messages = [
        {"role": "system", "content": "You are a coding agent. Use the tools to change files."},
        {"role": "user", "content": request},
        {"role": "assistant", "content": "", "tool_calls": [{"id": "call_read_1", "type": "function", "function": {
            "name": "read", "arguments": json.dumps({"path": path})}}]},
        {"role": "tool", "tool_call_id": "call_read_1", "content": content},
    ]
    body = {"model": MODEL, **SAMPLING, "max_tokens": 6000 if THINKING else 1500, "tools": TOOLS,
            "chat_template_kwargs": {"enable_thinking": THINKING}, "messages": messages}
    req = urllib.request.Request(URL, json.dumps(body).encode(), {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=300))["choices"][0]["message"]


def why(old, content):
    """A short name for why `old` is not in `content`."""
    tabs, lines = old.replace("\t", "\\t"), old.replace("\n", "\\n")
    if any(c != old and c in content for c in (tabs, lines, tabs.replace("\n", "\\n"))):
        return "escape read as the character"  # wrote "\t" (a tab) for the two characters backslash, t
    if "\n" not in old and "\\n" in old and old.replace("\\n", "\n") in content:
        return "double-escaped newlines"
    if old.replace('\\"', '"') in content or old.replace("\\\\", "\\") in content:
        return "extra backslashes"
    if old.replace("\\", "\\\\") in content:
        return "missing backslashes"
    if old.strip() and len(old.strip()) > 3 and old.strip() in content:
        return "edge whitespace"
    return "text differs"


def main():
    for name, (path, content, request) in FILES.items():
        tally = {"edit": 0, "found": 0, "parses after": 0, "no call": 0, "other tool": 0, "bad json": 0}
        misses = {}
        for _ in range(N):
            msg = ask(path, content, request)
            calls = msg.get("tool_calls") or []
            fn = calls[0]["function"] if calls else None
            if fn is None:
                tally["no call"] += 1
                if "<tool_call>" in (msg.get("content") or ""):
                    tally["call left as text"] = tally.get("call left as text", 0) + 1
                continue
            if fn["name"] != "edit":
                tally["other tool"] += 1
                continue
            tally["edit"] += 1
            try:
                edits = json.loads(fn["arguments"]).get("edits") or []
            except json.JSONDecodeError:
                tally["bad json"] += 1
                continue
            olds = [e.get("oldText", "") for e in edits if isinstance(e, dict)]
            bad = [o for o in olds if content.count(o) != 1]
            if not olds or bad:
                for o in bad or [""]:
                    k = why(o, content)
                    misses[k] = misses.get(k, 0) + 1
                continue
            tally["found"] += 1
            new = content
            for e in edits:
                new = new.replace(e["oldText"], e.get("newText", ""), 1)
            try:
                ast.parse(new)
                tally["parses after"] += 1
            except SyntaxError:
                pass
        print(name, tally, "misses:", misses, flush=True)


if __name__ == "__main__":
    main()
