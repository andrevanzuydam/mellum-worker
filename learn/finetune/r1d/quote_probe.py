"""Quote probe: ask the served 1.5B to write one small module, many times, and count files that do not parse.

Same tools shape as Pi's `write`; thinking off; the profile's sampling (temperature 0.6, top_p 0.95). Another server:
PROBE_URL, PROBE_MODEL and PROBE_SAMPLING (JSON), e.g. the lab Mellum with its own profile's sampling.
Tasks differ only in the quotes the code needs. Serve a model on :8091, then

    uv run --no-project python learn/finetune/r1d/quote_probe.py 20
"""
import ast
import os
import json
import sys
import urllib.request

URL = os.environ.get("PROBE_URL", "http://127.0.0.1:8091/v1/chat/completions")
MODEL = os.environ.get("PROBE_MODEL", "r1d")
SAMPLING = json.loads(os.environ.get("PROBE_SAMPLING", '{"temperature": 0.6, "top_p": 0.95}'))
SYSTEM = os.environ.get("PROBE_SYSTEM", "You are a coding agent. Use the tools to change files.")
N = int(sys.argv[1]) if len(sys.argv) > 1 else 12
TOOLS = [{"type": "function", "function": {
    "name": "write", "description": "Write content to a file. Creates the file if it does not exist.",
    "parameters": {"type": "object", "properties": {
        "path": {"type": "string", "description": "Path to the file"},
        "content": {"type": "string", "description": "Content to write"}},
        "required": ["path", "content"]}}}]
TASKS = {
    "no-quotes": "Create `add.py` with a function `add(a, b)` that returns a + b.",
    "empty-string": 'Create `blank.py` with a function `is_blank(s)` that returns True when `s.strip()` is the empty string `""`.',
    "docstring": "Create `square.py` with a function `square(x)` that returns x * x. Give the function a docstring.",
    "empty-single": "Create `blank1.py` with a function `is_blank(s)` that returns True when `s.strip()` is the empty string `''` (written with single quotes).",
    "nested-quote": 'Create `unit.py` with a function `check_unit(u)` that raises ValueError with the message: Unit must be "C" or "F" when `u` is not C or F, and otherwise returns u.',
    "string-literals": "Create `greet.py` with a function `greet(name)` that returns the text Hello, then the name, then an exclamation mark, for example `Hello, Ada!`.",
}


def ask(prompt):
    body = {"model": MODEL, **SAMPLING, "max_tokens": 1500, "tools": TOOLS,
            "chat_template_kwargs": {"enable_thinking": False},
            "messages": [{"role": "system", "content": SYSTEM},
                         {"role": "user", "content": prompt}]}
    req = urllib.request.Request(URL, json.dumps(body).encode(), {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=300))["choices"][0]["message"]


for name, prompt in TASKS.items():
    tally = {"write": 0, "parses": 0, "no call": 0, "other tool": 0}
    bad = []
    for _ in range(N):
        msg = ask(prompt)
        calls = msg.get("tool_calls") or []
        if not calls:
            tally["no call"] += 1
            continue
        fn = calls[0]["function"]
        if fn["name"] != "write":
            tally["other tool"] += 1
            continue
        tally["write"] += 1
        try:
            content = json.loads(fn["arguments"]).get("content", "")
        except json.JSONDecodeError:
            tally["bad json"] = tally.get("bad json", 0) + 1
            bad.append("arguments not valid JSON | " + fn["arguments"][:100])
            continue
        try:
            ast.parse(content)
            tally["parses"] += 1
        except SyntaxError as e:
            bad.append(f"{e.msg} | {content.splitlines()[e.lineno - 1] if e.lineno and e.lineno <= len(content.splitlines()) else ''}")
    print(name, tally)
    for b in bad[:4]:
        print("   ", b[:140])
