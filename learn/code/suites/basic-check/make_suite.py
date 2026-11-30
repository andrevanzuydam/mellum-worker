"""basic-check: eight small write-a-function tasks, held out from all training, to see whether the student can code.

Each task gives the whole spec in the prompt, asks for one module at the project root, and is graded by hidden
tests. Every grader is checked green on the reference below and red on the empty project before it is written.
The references live only here; the task folders never carry them.

    uv run python suites/basic-check/make_suite.py
"""
import json
import os
import shutil
import subprocess
import tempfile
import textwrap
from pathlib import Path

HERE = Path(__file__).resolve().parent

TASKS = {
    "bc-clamp": dict(
        module="clamp", spec="""
`clamp(value, low, high)` returns `value` limited to the range `low` to `high`, both ends included. If `low` is
greater than `high` it raises `ValueError`.""",
        ref="""
def clamp(value, low, high):
    if low > high:
        raise ValueError("low is greater than high")
    return max(low, min(value, high))
""",
        tests="""
import pytest
from clamp import clamp


def test_inside_and_at_the_ends():
    assert clamp(5, 1, 10) == 5
    assert clamp(1, 1, 10) == 1 and clamp(10, 1, 10) == 10


def test_outside_is_limited():
    assert clamp(-3, 0, 4) == 0 and clamp(9.5, 0, 4) == 4


def test_low_above_high_raises():
    with pytest.raises(ValueError):
        clamp(1, 5, 2)
"""),
    "bc-chunk": dict(
        module="chunks", spec="""
`chunk(items, size)` splits the list `items` into consecutive lists of `size` items; the last list holds whatever
is left. An empty list gives an empty list. A `size` below 1 raises `ValueError`.""",
        ref="""
def chunk(items, size):
    if size < 1:
        raise ValueError("size must be at least 1")
    return [items[i:i + size] for i in range(0, len(items), size)]
""",
        tests="""
import pytest
from chunks import chunk


def test_even_and_uneven_splits():
    assert chunk([1, 2, 3, 4], 2) == [[1, 2], [3, 4]]
    assert chunk([1, 2, 3, 4, 5], 2) == [[1, 2], [3, 4], [5]]


def test_empty_and_oversized():
    assert chunk([], 3) == []
    assert chunk(["a"], 5) == [["a"]]


def test_size_below_one_raises():
    with pytest.raises(ValueError):
        chunk([1], 0)
"""),
    "bc-initials": dict(
        module="initials", spec="""
`initials(name)` returns the capital initial of each part of a name, each followed by a full stop: `"ada
lovelace"` gives `"A.L."`. Parts are separated by spaces or hyphens, and extra spaces are ignored. An empty or
blank name gives `""`.""",
        ref="""
import re


def initials(name):
    return "".join(p[0].upper() + "." for p in re.split(r"[\\s-]+", name) if p)
""",
        tests="""
from initials import initials


def test_two_parts():
    assert initials("ada lovelace") == "A.L."


def test_hyphens_and_extra_spaces():
    assert initials("  jean-luc   picard ") == "J.L.P."


def test_blank_name():
    assert initials("") == "" and initials("   ") == ""
"""),
    "bc-roman": dict(
        module="roman", spec="""
`to_roman(n)` returns the Roman numeral for a whole number from 1 to 3999, in the usual subtractive form (4 is
`"IV"`, 1994 is `"MCMXCIV"`). Any other number raises `ValueError`.""",
        ref="""
PAIRS = [(1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"), (50, "L"), (40, "XL"),
         (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]


def to_roman(n):
    if not 1 <= n <= 3999:
        raise ValueError("out of range")
    out = ""
    for value, letters in PAIRS:
        while n >= value:
            out, n = out + letters, n - value
    return out
""",
        tests="""
import pytest
from roman import to_roman


def test_simple_and_subtractive():
    assert [to_roman(n) for n in (1, 4, 9, 14, 40)] == ["I", "IV", "IX", "XIV", "XL"]


def test_large_numbers():
    assert to_roman(1994) == "MCMXCIV" and to_roman(3999) == "MMMCMXCIX"


def test_out_of_range_raises():
    for n in (0, -1, 4000):
        with pytest.raises(ValueError):
            to_roman(n)
"""),
    "bc-runlength": dict(
        module="runlength", spec="""
`encode(text)` writes each run of the same character as the character followed by the run's length:
`"aaab"` gives `"a3b1"`. `decode(code)` turns that back into the text; lengths can have more than one digit.
Both give `""` for `""`. The text contains no digits.""",
        ref="""
import itertools
import re


def encode(text):
    return "".join(f"{ch}{len(list(run))}" for ch, run in itertools.groupby(text))


def decode(code):
    return "".join(ch * int(n) for ch, n in re.findall(r"(\\D)(\\d+)", code))
""",
        tests="""
from runlength import decode, encode


def test_encode():
    assert encode("aaab") == "a3b1" and encode("abc") == "a1b1c1"


def test_decode_with_long_runs():
    assert decode("x12y1") == "x" * 12 + "y"


def test_round_trip_and_empty():
    text = "zzzzzzzzzzzqq r"
    assert decode(encode(text)) == text
    assert encode("") == "" and decode("") == ""
"""),
    "bc-median": dict(
        module="stats", spec="""
`median(numbers)` returns the middle value of a list of numbers once sorted; for an even count, the mean of the
two middle values. It does not change the list it is given. An empty list raises `ValueError`.""",
        ref="""
def median(numbers):
    if not numbers:
        raise ValueError("empty")
    s = sorted(numbers)
    mid = len(s) // 2
    return s[mid] if len(s) % 2 else (s[mid - 1] + s[mid]) / 2
""",
        tests="""
import pytest
from stats import median


def test_odd_and_even_counts():
    assert median([3, 1, 2]) == 2
    assert median([4, 1, 3, 2]) == 2.5


def test_leaves_the_list_alone():
    data = [5, 3, 9]
    median(data)
    assert data == [5, 3, 9]


def test_empty_raises():
    with pytest.raises(ValueError):
        median([])
"""),
    "bc-unique": dict(
        module="unique", spec="""
`unique(items)` returns the items of a list without repeats, in the order each was first seen. With
`key=` a function, two items count as repeats when the function gives the same result for both.""",
        ref="""
def unique(items, key=None):
    seen, out = set(), []
    for item in items:
        k = key(item) if key else item
        if k not in seen:
            seen.add(k)
            out.append(item)
    return out
""",
        tests="""
from unique import unique


def test_keeps_first_seen_order():
    assert unique([3, 1, 3, 2, 1]) == [3, 1, 2]


def test_key_function():
    assert unique(["Pear", "apple", "pear", "APPLE"], key=str.lower) == ["Pear", "apple"]


def test_empty():
    assert unique([]) == []
"""),
    "bc-temperature": dict(
        module="temperature", spec="""
`to_celsius(reading)` takes a reading such as `"21.5C"` or `"70F"` (a number then `C` or `F`, either case,
spaces allowed around it) and returns degrees Celsius as a float rounded to 1 decimal place. Anything else raises
`ValueError`.""",
        ref="""
import re


def to_celsius(reading):
    m = re.fullmatch(r"\\s*(-?\\d+(?:\\.\\d+)?)\\s*([cCfF])\\s*", reading)
    if not m:
        raise ValueError(reading)
    value = float(m.group(1))
    return round(value if m.group(2) in "cC" else (value - 32) * 5 / 9, 1)
""",
        tests="""
import pytest
from temperature import to_celsius


def test_celsius_passes_through():
    assert to_celsius("21.5C") == 21.5 and to_celsius(" -4 c ") == -4.0


def test_fahrenheit_converts():
    assert to_celsius("70F") == 21.1 and to_celsius("32f") == 0.0


def test_bad_readings_raise():
    for bad in ("", "21", "C21", "21K", "abcF"):
        with pytest.raises(ValueError):
            to_celsius(bad)
"""),
}

AGENTS = """# {name}

A small Python project.

- Test command: uv run python -m pytest tests
- Run Python commands with uv run.
- Keep changes scoped to the task; do not weaken existing tests.
- Before reporting completion, run the test command and report its result.
"""
PYPROJECT = """[project]
name = "{name}"
version = "0.1.0"
requires-python = "==3.13.*"
dependencies = []

[dependency-groups]
dev = ["pytest"]
"""
LAYOUT = {"allow": ["*.py", "**/*.py", "tests/**"],
          "ignore": [".venv/**", "__pycache__/**", "*.pyc", ".pytest_cache/**", "grader_tests/**", "uv.lock"]}


def grade(module_text, tests_text, module):
    """'green', 'red' or 'broken' for the hidden tests against a project holding `module_text` (None: no module)."""
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        if module_text is not None:
            (d / f"{module}.py").write_text(module_text)
        (d / "grader_tests").mkdir()
        (d / "grader_tests" / "test_hidden.py").write_text(tests_text)
        env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"} | {"PYTHONPATH": str(d)}
        r = subprocess.run(["uv", "run", "--no-project", "--with", "pytest", "pytest", "-q", "grader_tests"],
                           cwd=d, env=env, capture_output=True, text=True)
        return {0: "green", 1: "red", 2: "red"}.get(r.returncode, "broken")


def build():
    for name, t in TASKS.items():
        tests = textwrap.dedent(t["tests"]).lstrip()
        ref = textwrap.dedent(t["ref"]).lstrip()
        assert grade(ref, tests, t["module"]) == "green", f"{name}: reference fails its grader"
        assert grade(None, tests, t["module"]) == "red", f"{name}: grader passes with no module"
        out = HERE / name
        if out.exists():
            shutil.rmtree(out)
        (out / "base" / "tests").mkdir(parents=True)
        (out / "base" / "tests" / "__init__.py").write_text("")
        (out / "base" / "AGENTS.md").write_text(AGENTS.format(name=name))
        (out / "base" / "pyproject.toml").write_text(PYPROJECT.format(name=name))
        (out / "base" / ".python-version").write_text("3.13\n")
        test_file = f"test_{t['module']}.py"
        (out / "grader").mkdir()
        (out / "grader" / test_file).write_text(tests)
        ids = [f"grader_tests/{test_file}::{line.split('(')[0][4:]}"
               for line in tests.splitlines() if line.startswith("def test_")]
        (out / "expected.json").write_text(json.dumps(ids, indent=2) + "\n")
        (out / "layout.json").write_text(json.dumps(LAYOUT, indent=2) + "\n")
        (out / "task.json").write_text(json.dumps({"python": "3.13", "kind": "build", "theme": "basic"}) + "\n")
        (out / "prompts").mkdir()
        spec = textwrap.dedent(t["spec"]).strip()
        (out / "prompts" / "01.md").write_text(
            f"Create `{t['module']}.py` at the project root.\n\n{spec}\n\n"
            "Add tests under `tests/` and run the test command.\n")
        print(name, "ok")


if __name__ == "__main__":
    build()
