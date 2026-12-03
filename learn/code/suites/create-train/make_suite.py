"""Build create-train: twenty small tasks that each start by creating the module the prompt names.

The training data behind u900-t3 creates a new non-test module in 24 of 4,962 steps, and the student, given a
basic-check task, tries `edit` on a file that does not exist and never writes it. These tasks give the teacher
that step to show: the whole spec in the prompt, one new module named there, hidden tests to grade it.

They are training tasks, never eval: the functions differ from the held-out basic check's, and the request is
worded four ways, none of them the basic check's, so no one phrasing becomes the cue. Every grader is checked
green on the reference below and red on the empty project before it is written; the references live only here.
The project files and grader helper are the basic check's own, so the two differ only in the task.

    uv run python learn/code/suites/create-train/make_suite.py
"""
import importlib.util
import json
import shutil
import textwrap
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("bc_make", HERE.parent / "basic-check" / "make_suite.py")
bc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bc)

WORDINGS = [
    "This project needs a new module, `{m}.py`, in its root folder.\n\n{spec}\n\n"
    "Write it, cover it with tests in `tests/`, and run them.\n",
    "{spec}\n\nPut this in a new file `{m}.py` next to `pyproject.toml`, add tests under `tests/`, and run the test "
    "command before you finish.\n",
    "Write `{m}.py` at the top of the project; it does not exist yet.\n\n{spec}\n\n"
    "Tests go in `tests/`. Run them and report the result.\n",
    "Add a module `{m}.py` to the project root.\n\n{spec}\n\nTest it under `tests/` and run the tests.\n",
]

TASKS = {
    "ct-slugify": dict(module="slugs", spec="""
`slugify(text)` turns a title into a URL slug: lower case, each run of characters that are not letters or digits
becomes one hyphen, and no hyphen at either end. `"Hello, World!"` gives `"hello-world"`.""",
        ref="""
import re


def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
""",
        tests="""
from slugs import slugify


def test_title():
    assert slugify("Hello, World!") == "hello-world"


def test_runs_and_ends():
    assert slugify("  --Python 3.13 -- notes  ") == "python-3-13-notes"


def test_empty():
    assert slugify("") == "" and slugify("!!!") == ""
"""),
    "ct-palindrome": dict(module="palindrome", spec="""
`is_palindrome(text)` says whether `text` reads the same both ways once case and every character that is not a
letter or digit are ignored. An empty string counts as a palindrome.""",
        ref="""
def is_palindrome(text):
    s = [c.lower() for c in text if c.isalnum()]
    return s == s[::-1]
""",
        tests="""
from palindrome import is_palindrome


def test_simple():
    assert is_palindrome("level") and not is_palindrome("levels")


def test_ignores_case_and_punctuation():
    assert is_palindrome("A man, a plan, a canal: Panama")


def test_empty():
    assert is_palindrome("")
"""),
    "ct-wordcount": dict(module="wordcount", spec="""
`count_words(text)` returns a dict from each word to how many times it appears. Words are runs of letters,
compared in lower case; anything else separates them. An empty text gives `{}`.""",
        ref="""
import re
from collections import Counter


def count_words(text):
    return dict(Counter(w.lower() for w in re.findall(r"[A-Za-z]+", text)))
""",
        tests="""
from wordcount import count_words


def test_counts_in_lower_case():
    assert count_words("The cat and the hat") == {"the": 2, "cat": 1, "and": 1, "hat": 1}


def test_punctuation_separates():
    assert count_words("one,two;one") == {"one": 2, "two": 1}


def test_empty():
    assert count_words("") == {}
"""),
    "ct-flatten": dict(module="flatten", spec="""
`flatten(items)` returns the values of a list that may hold lists, to any depth, as one flat list in order.
Tuples and strings are values, not lists.""",
        ref="""
def flatten(items):
    out = []
    for item in items:
        if isinstance(item, list):
            out.extend(flatten(item))
        else:
            out.append(item)
    return out
""",
        tests="""
from flatten import flatten


def test_nested():
    assert flatten([1, [2, [3, [4]]], 5]) == [1, 2, 3, 4, 5]


def test_tuples_and_strings_stay_whole():
    assert flatten([(1, 2), ["ab", ["c"]]]) == [(1, 2), "ab", "c"]


def test_empty_lists():
    assert flatten([]) == [] and flatten([[], [[]]]) == []
"""),
    "ct-caesar": dict(module="caesar", spec="""
`encrypt(text, shift)` moves each letter `shift` places along the alphabet, wrapping from z to a and keeping its
case; other characters are unchanged. `decrypt(text, shift)` undoes it. `shift` may be negative or above 26.""",
        ref="""
def _move(text, shift):
    out = []
    for c in text:
        if c.isascii() and c.isalpha():
            base = ord("A") if c.isupper() else ord("a")
            out.append(chr((ord(c) - base + shift) % 26 + base))
        else:
            out.append(c)
    return "".join(out)


def encrypt(text, shift):
    return _move(text, shift)


def decrypt(text, shift):
    return _move(text, -shift)
""",
        tests="""
from caesar import decrypt, encrypt


def test_shift_and_wrap():
    assert encrypt("abc xyz", 3) == "def abc"


def test_case_and_other_characters():
    assert encrypt("Hello, World!", 1) == "Ifmmp, Xpsme!"


def test_round_trip_with_large_and_negative_shifts():
    for shift in (29, -5):
        assert decrypt(encrypt("Mixed Case 42", shift), shift) == "Mixed Case 42"
"""),
    "ct-duration": dict(module="duration", spec="""
`parse_duration(text)` reads a duration such as `"1h30m"`, `"45s"` or `"2h5s"` (hours `h`, minutes `m`, seconds
`s`, each at most once and in that order) and returns the total in seconds. Anything else, including an empty
string, raises `ValueError`.""",
        ref="""
import re


def parse_duration(text):
    m = re.fullmatch(r"(?:(\\d+)h)?(?:(\\d+)m)?(?:(\\d+)s)?", text)
    if not text or not m:
        raise ValueError(text)
    h, mi, s = (int(g) if g else 0 for g in m.groups())
    return h * 3600 + mi * 60 + s
""",
        tests="""
import pytest
from duration import parse_duration


def test_parts():
    assert parse_duration("1h30m") == 5400 and parse_duration("45s") == 45


def test_skipped_part():
    assert parse_duration("2h5s") == 7205


def test_bad_input_raises():
    for bad in ("", "5x", "30m1h", "h"):
        with pytest.raises(ValueError):
            parse_duration(bad)
"""),
    "ct-case": dict(module="case", spec="""
`snake_to_camel(name)` turns `"read_file_now"` into `"readFileNow"`; `camel_to_snake(name)` turns `"readFileNow"`
into `"read_file_now"`. A name with one word is returned unchanged by both.""",
        ref="""
import re


def snake_to_camel(name):
    first, *rest = name.split("_")
    return first + "".join(p.capitalize() for p in rest)


def camel_to_snake(name):
    return re.sub(r"(?<!^)([A-Z])", r"_\\1", name).lower()
""",
        tests="""
from case import camel_to_snake, snake_to_camel


def test_snake_to_camel():
    assert snake_to_camel("read_file_now") == "readFileNow"


def test_camel_to_snake():
    assert camel_to_snake("readFileNow") == "read_file_now"


def test_one_word():
    assert snake_to_camel("name") == "name" and camel_to_snake("name") == "name"
"""),
    "ct-intervals": dict(module="intervals", spec="""
`merge(intervals)` takes a list of `(start, end)` pairs and returns them merged where they overlap or touch,
sorted by start, as a list of tuples. The input may be in any order; an empty list gives `[]`.""",
        ref="""
def merge(intervals):
    out = []
    for start, end in sorted(intervals):
        if out and start <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], end))
        else:
            out.append((start, end))
    return out
""",
        tests="""
from intervals import merge


def test_overlapping_and_unsorted():
    assert merge([(5, 8), (1, 3), (2, 4)]) == [(1, 4), (5, 8)]


def test_touching_merge_and_contained():
    assert merge([(1, 2), (2, 3), (0, 10)]) == [(0, 10)]


def test_empty():
    assert merge([]) == []
"""),
    "ct-rotate": dict(module="rotate", spec="""
`rotate(items, k)` returns a new list with the items of `items` moved `k` places to the right, wrapping around;
a negative `k` moves them left. The given list is not changed. An empty list gives `[]` for any `k`.""",
        ref="""
def rotate(items, k):
    if not items:
        return []
    k %= len(items)
    return items[-k:] + items[:-k] if k else list(items)
""",
        tests="""
from rotate import rotate


def test_right_and_left():
    assert rotate([1, 2, 3, 4], 1) == [4, 1, 2, 3]
    assert rotate([1, 2, 3, 4], -1) == [2, 3, 4, 1]


def test_large_k_and_no_change_to_input():
    data = [1, 2, 3]
    assert rotate(data, 7) == [3, 1, 2]
    assert data == [1, 2, 3]


def test_empty():
    assert rotate([], 3) == []
"""),
    "ct-running": dict(module="running", spec="""
`running_total(numbers)` returns the list of sums so far: `[1, 2, 3]` gives `[1, 3, 6]`. `running_max(numbers)`
returns the largest value seen so far at each place. Both give `[]` for `[]`.""",
        ref="""
from itertools import accumulate


def running_total(numbers):
    return list(accumulate(numbers))


def running_max(numbers):
    return list(accumulate(numbers, max))
""",
        tests="""
from running import running_max, running_total


def test_total():
    assert running_total([1, 2, 3]) == [1, 3, 6] and running_total([5, -5, 2]) == [5, 0, 2]


def test_max():
    assert running_max([3, 1, 4, 1, 5]) == [3, 3, 4, 4, 5]


def test_empty():
    assert running_total([]) == [] and running_max([]) == []
"""),
    "ct-kvparse": dict(module="kvparse", spec="""
`parse_pairs(text)` reads `"a=1; b = two"` into `{"a": "1", "b": "two"}`: pairs are separated by `;`, keys and
values have spaces stripped, empty pieces are skipped. A piece without `=` or with an empty key raises
`ValueError`.""",
        ref="""
def parse_pairs(text):
    out = {}
    for piece in text.split(";"):
        if not piece.strip():
            continue
        if "=" not in piece:
            raise ValueError(piece)
        key, value = (p.strip() for p in piece.split("=", 1))
        if not key:
            raise ValueError(piece)
        out[key] = value
    return out
""",
        tests="""
import pytest
from kvparse import parse_pairs


def test_pairs_and_spaces():
    assert parse_pairs("a=1; b = two") == {"a": "1", "b": "two"}


def test_empty_pieces_skipped():
    assert parse_pairs(";x=;; ") == {"x": ""} and parse_pairs("") == {}


def test_bad_pieces_raise():
    for bad in ("a=1; b", "=3"):
        with pytest.raises(ValueError):
            parse_pairs(bad)
"""),
    "ct-luhn": dict(module="luhn", spec="""
`is_valid(number)` checks a card-style number string with the Luhn checksum. Spaces are ignored; any other
character that is not a digit, or fewer than 2 digits, makes it invalid.""",
        ref="""
def is_valid(number):
    digits = number.replace(" ", "")
    if len(digits) < 2 or not digits.isdigit():
        return False
    total = 0
    for i, d in enumerate(reversed(digits)):
        n = int(d)
        if i % 2:
            n = n * 2 - 9 if n > 4 else n * 2
        total += n
    return total % 10 == 0
""",
        tests="""
from luhn import is_valid


def test_valid_numbers():
    assert is_valid("4539 3195 0343 6467") and is_valid("059")


def test_invalid_checksum():
    assert not is_valid("8273 1232 7352 0569")


def test_bad_characters_and_short():
    assert not is_valid("055-444-285") and not is_valid("0") and not is_valid(" 0 ")
"""),
    "ct-search": dict(module="search", spec="""
`binary_search(items, target)` returns the index of `target` in the sorted list `items`, or `-1` if it is not
there. It must not scan the list item by item.""",
        ref="""
def binary_search(items, target):
    lo, hi = 0, len(items) - 1
    while lo <= hi:
        mid = (lo + hi) // 2
        if items[mid] == target:
            return mid
        if items[mid] < target:
            lo = mid + 1
        else:
            hi = mid - 1
    return -1
""",
        tests="""
from search import binary_search


def test_found_at_any_place():
    items = [1, 3, 5, 7, 9, 11]
    assert [binary_search(items, x) for x in items] == [0, 1, 2, 3, 4, 5]


def test_missing():
    assert binary_search([1, 3, 5], 4) == -1 and binary_search([1, 3, 5], 99) == -1


def test_empty():
    assert binary_search([], 1) == -1
"""),
    "ct-grouping": dict(module="grouping", spec="""
`group_by_length(words)` returns a dict from each word length to the words of that length, in the order they
appear; the dict's keys run from the shortest length up.""",
        ref="""
def group_by_length(words):
    out = {}
    for w in words:
        out.setdefault(len(w), []).append(w)
    return dict(sorted(out.items()))
""",
        tests="""
from grouping import group_by_length


def test_groups_keep_order():
    assert group_by_length(["bb", "a", "cc", "ddd"]) == {1: ["a"], 2: ["bb", "cc"], 3: ["ddd"]}


def test_keys_sorted():
    assert list(group_by_length(["xyz", "q", "pq"])) == [1, 2, 3]


def test_empty():
    assert group_by_length([]) == {}
"""),
    "ct-truncate": dict(module="truncate", spec="""
`truncate(text, width)` returns `text` unchanged if it fits in `width` characters; otherwise it cuts it so that,
with `"..."` added at the end, it is exactly `width` long. A `width` below 4 raises `ValueError`.""",
        ref="""
def truncate(text, width):
    if width < 4:
        raise ValueError("width must be at least 4")
    return text if len(text) <= width else text[:width - 3] + "..."
""",
        tests="""
import pytest
from truncate import truncate


def test_fits():
    assert truncate("short", 10) == "short" and truncate("exact", 5) == "exact"


def test_cut_to_width():
    out = truncate("a long sentence", 8)
    assert out == "a lon..." and len(out) == 8


def test_small_width_raises():
    with pytest.raises(ValueError):
        truncate("anything", 3)
"""),
    "ct-anagram": dict(module="anagram", spec="""
`find_anagrams(word, candidates)` returns the candidates that are anagrams of `word`, in their given order.
Letters are compared without case; a candidate that is the same word as `word` (ignoring case) is not counted.""",
        ref="""
def find_anagrams(word, candidates):
    key = sorted(word.lower())
    return [c for c in candidates if c.lower() != word.lower() and sorted(c.lower()) == key]
""",
        tests="""
from anagram import find_anagrams


def test_finds_in_order():
    assert find_anagrams("listen", ["enlist", "google", "inlets", "banana"]) == ["enlist", "inlets"]


def test_case_and_same_word():
    assert find_anagrams("Orchestra", ["cartHorse", "orchestra", "radishes"]) == ["cartHorse"]


def test_none():
    assert find_anagrams("abc", []) == []
"""),
    "ct-percent": dict(module="percent", spec="""
`percent(part, whole)` returns `part` as a share of `whole`, formatted with one decimal place and a percent sign:
`percent(17, 40)` gives `"42.5%"`. A `whole` of 0 raises `ZeroDivisionError`.""",
        ref="""
def percent(part, whole):
    if whole == 0:
        raise ZeroDivisionError("whole is 0")
    return f"{part / whole * 100:.1f}%"
""",
        tests="""
import pytest
from percent import percent


def test_formats_one_decimal():
    assert percent(17, 40) == "42.5%" and percent(1, 3) == "33.3%"


def test_whole_and_over():
    assert percent(5, 5) == "100.0%" and percent(3, 2) == "150.0%"


def test_zero_whole_raises():
    with pytest.raises(ZeroDivisionError):
        percent(1, 0)
"""),
    "ct-stack": dict(module="stack", spec="""
A class `Stack` with `push(item)`, `pop()` (removes and returns the newest item), `peek()` (returns it without
removing it) and `len(stack)`. `pop()` and `peek()` on an empty stack raise `IndexError`.""",
        ref="""
class Stack:
    def __init__(self):
        self._items = []

    def push(self, item):
        self._items.append(item)

    def pop(self):
        if not self._items:
            raise IndexError("pop from empty stack")
        return self._items.pop()

    def peek(self):
        if not self._items:
            raise IndexError("peek at empty stack")
        return self._items[-1]

    def __len__(self):
        return len(self._items)
""",
        tests="""
import pytest
from stack import Stack


def test_last_in_first_out():
    s = Stack()
    s.push(1)
    s.push(2)
    assert s.peek() == 2 and s.pop() == 2 and s.pop() == 1


def test_length():
    s = Stack()
    assert len(s) == 0
    s.push("a")
    assert len(s) == 1


def test_empty_raises():
    with pytest.raises(IndexError):
        Stack().pop()
    with pytest.raises(IndexError):
        Stack().peek()
"""),
    "ct-matrix": dict(module="matrix", spec="""
`transpose(rows)` returns the transpose of a matrix given as a list of equal-length lists. Rows of different
lengths raise `ValueError`. An empty matrix gives `[]`.""",
        ref="""
def transpose(rows):
    if any(len(r) != len(rows[0]) for r in rows):
        raise ValueError("rows differ in length")
    return [list(col) for col in zip(*rows)]
""",
        tests="""
import pytest
from matrix import transpose


def test_rectangular():
    assert transpose([[1, 2, 3], [4, 5, 6]]) == [[1, 4], [2, 5], [3, 6]]


def test_single_row_and_empty():
    assert transpose([[7, 8]]) == [[7], [8]] and transpose([]) == []


def test_ragged_raises():
    with pytest.raises(ValueError):
        transpose([[1, 2], [3]])
"""),
    "ct-fizzbuzz": dict(module="fizzbuzz", spec="""
`fizzbuzz(n)` returns a list of strings for the numbers 1 to `n`: `"Fizz"` for multiples of 3, `"Buzz"` for
multiples of 5, `"FizzBuzz"` for both, otherwise the number. `n` of 0 gives `[]`; a negative `n` raises
`ValueError`.""",
        ref="""
def fizzbuzz(n):
    if n < 0:
        raise ValueError("n is negative")
    return ["Fizz" * (i % 3 == 0) + "Buzz" * (i % 5 == 0) or str(i) for i in range(1, n + 1)]
""",
        tests="""
import pytest
from fizzbuzz import fizzbuzz


def test_first_fifteen():
    out = fizzbuzz(15)
    assert out[:5] == ["1", "2", "Fizz", "4", "Buzz"] and out[14] == "FizzBuzz"


def test_zero():
    assert fizzbuzz(0) == []


def test_negative_raises():
    with pytest.raises(ValueError):
        fizzbuzz(-1)
"""),
}


def build():
    for i, (name, t) in enumerate(TASKS.items()):
        tests = textwrap.dedent(t["tests"]).lstrip()
        ref = textwrap.dedent(t["ref"]).lstrip()
        assert bc.grade(ref, tests, t["module"]) == "green", f"{name}: reference fails its grader"
        assert bc.grade(None, tests, t["module"]) == "red", f"{name}: grader passes with no module"
        out = HERE / name
        if out.exists():
            shutil.rmtree(out)
        (out / "base" / "tests").mkdir(parents=True)
        (out / "base" / "tests" / "__init__.py").write_text("")
        (out / "base" / "AGENTS.md").write_text(bc.AGENTS.format(name=name))
        (out / "base" / "pyproject.toml").write_text(bc.PYPROJECT.format(name=name))
        (out / "base" / ".python-version").write_text("3.13\n")
        test_file = f"test_{t['module']}.py"
        (out / "grader").mkdir()
        (out / "grader" / test_file).write_text(tests)
        ids = [f"grader_tests/{test_file}::{line.split('(')[0][4:]}"
               for line in tests.splitlines() if line.startswith("def test_")]
        (out / "expected.json").write_text(json.dumps(ids, indent=2) + "\n")
        (out / "layout.json").write_text(json.dumps(bc.LAYOUT, indent=2) + "\n")
        (out / "task.json").write_text(json.dumps({"python": "3.13", "kind": "build", "theme": "create"}) + "\n")
        (out / "prompts").mkdir()
        spec = textwrap.dedent(t["spec"]).strip()
        (out / "prompts" / "01.md").write_text(WORDINGS[i % len(WORDINGS)].format(m=t["module"], spec=spec))
        print(name, "ok")


if __name__ == "__main__":
    build()
