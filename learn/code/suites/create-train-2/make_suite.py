"""Build create-train-2: twenty more create-a-module tasks, each a step past create-train's.

create-train taught the teacher's first step on a new module: u900-t4, trained on it, made the named module in
8 of 8 basic-check sessions with thinking on (u900-t3: 3) and passed 4 of 8 (u900-t3: 0). These tasks give it
more of the same step on slightly bigger modules: two or three functions, or a small class, from a spec in the
prompt. None is a basic-check function or a create-train one. The build, wordings, project files and grader
checks are create-train's own (each grader green on its reference, red on the empty project).

    uv run python learn/code/suites/create-train-2/make_suite.py
"""
import importlib.util
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("ct_make", HERE.parent / "create-train" / "make_suite.py")
ct = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ct)

TASKS = {
    "ct2-bank": dict(module="bank", spec="""
A class `Account(owner, balance=0)` keeps `owner` and `balance` as attributes. `deposit(amount)` adds to the
balance and `withdraw(amount)` takes from it; both return the new balance. An amount of zero or less raises
`ValueError`, and so does a withdrawal larger than the balance, leaving the balance unchanged.""",
        ref="""
class Account:
    def __init__(self, owner, balance=0):
        self.owner = owner
        self.balance = balance

    def deposit(self, amount):
        if amount <= 0:
            raise ValueError("amount must be positive")
        self.balance += amount
        return self.balance

    def withdraw(self, amount):
        if amount <= 0 or amount > self.balance:
            raise ValueError("bad amount")
        self.balance -= amount
        return self.balance
""",
        tests="""
import pytest
from bank import Account


def test_deposit_and_withdraw():
    a = Account("ann", 10)
    assert a.deposit(5) == 15 and a.withdraw(12) == 3 and a.balance == 3 and a.owner == "ann"


def test_default_balance():
    assert Account("bo").balance == 0


def test_bad_amounts_raise_and_keep_balance():
    a = Account("cy", 4)
    for bad in (lambda: a.deposit(0), lambda: a.withdraw(-1), lambda: a.withdraw(5)):
        with pytest.raises(ValueError):
            bad()
    assert a.balance == 4
"""),
    "ct2-queue": dict(module="fifo", spec="""
A class `Queue` holds items first in, first out. `enqueue(item)` adds at the back, `dequeue()` removes and returns
the front item, `is_empty()` says whether it holds nothing, and `len(queue)` gives its size. `dequeue()` on an
empty queue raises `IndexError`.""",
        ref="""
from collections import deque


class Queue:
    def __init__(self):
        self._items = deque()

    def enqueue(self, item):
        self._items.append(item)

    def dequeue(self):
        if not self._items:
            raise IndexError("dequeue from empty queue")
        return self._items.popleft()

    def is_empty(self):
        return not self._items

    def __len__(self):
        return len(self._items)
""",
        tests="""
import pytest
from fifo import Queue


def test_first_in_first_out():
    q = Queue()
    for x in "abc":
        q.enqueue(x)
    assert [q.dequeue(), q.dequeue()] == ["a", "b"] and len(q) == 1


def test_empty():
    q = Queue()
    assert q.is_empty() and len(q) == 0
    q.enqueue(1)
    assert not q.is_empty()


def test_dequeue_empty_raises():
    with pytest.raises(IndexError):
        Queue().dequeue()
"""),
    "ct2-barchart": dict(module="barchart", spec="""
`bar_chart(counts)` takes a dict of label to a whole number and returns one line per label, sorted by label, as
`"<label> | <stars>"` with one `*` per unit; a count of 0 gives `"<label> | "`. A negative count raises
`ValueError`. An empty dict gives `[]`.""",
        ref="""
def bar_chart(counts):
    if any(v < 0 for v in counts.values()):
        raise ValueError("negative count")
    return [f"{k} | {'*' * counts[k]}" for k in sorted(counts)]
""",
        tests="""
import pytest
from barchart import bar_chart


def test_sorted_lines():
    assert bar_chart({"b": 2, "a": 3}) == ["a | ***", "b | **"]


def test_zero_and_empty():
    assert bar_chart({"x": 0}) == ["x | "] and bar_chart({}) == []


def test_negative_raises():
    with pytest.raises(ValueError):
        bar_chart({"a": -1})
"""),
    "ct2-primes": dict(module="primes", spec="""
`is_prime(n)` says whether the whole number `n` is prime (0, 1 and negatives are not). `primes_up_to(n)` returns
the primes from 2 to `n` inclusive, in order, and `[]` when `n` is below 2.""",
        ref="""
def is_prime(n):
    if n < 2:
        return False
    i = 2
    while i * i <= n:
        if n % i == 0:
            return False
        i += 1
    return True


def primes_up_to(n):
    return [k for k in range(2, n + 1) if is_prime(k)]
""",
        tests="""
from primes import is_prime, primes_up_to


def test_is_prime():
    assert [k for k in range(-3, 14) if is_prime(k)] == [2, 3, 5, 7, 11, 13]


def test_primes_up_to():
    assert primes_up_to(20) == [2, 3, 5, 7, 11, 13, 17, 19] and primes_up_to(2) == [2]


def test_below_two():
    assert primes_up_to(1) == [] and primes_up_to(-5) == []
"""),
    "ct2-gcd": dict(module="divisors", spec="""
`gcd(a, b)` returns the greatest common divisor of two whole numbers, always zero or positive, with `gcd(0, 0)`
equal to 0. `lcm(a, b)` returns the least common multiple, always zero or positive, and 0 when either is 0. Do not
use `math.gcd` or `math.lcm`.""",
        ref="""
def gcd(a, b):
    a, b = abs(a), abs(b)
    while b:
        a, b = b, a % b
    return a


def lcm(a, b):
    if a == 0 or b == 0:
        return 0
    return abs(a * b) // gcd(a, b)
""",
        tests="""
from divisors import gcd, lcm


def test_gcd():
    assert gcd(12, 18) == 6 and gcd(-12, 18) == 6 and gcd(7, 0) == 7 and gcd(0, 0) == 0


def test_lcm():
    assert lcm(4, 6) == 12 and lcm(-4, 6) == 12


def test_lcm_zero():
    assert lcm(0, 5) == 0
"""),
    "ct2-wrap": dict(module="wrapping", spec="""
`wrap(text, width)` splits `text` into lines of at most `width` characters, breaking only between words (words
are separated by whitespace) and filling each line greedily. A word longer than `width` goes on a line of its own.
A `width` below 1 raises `ValueError`. Text with no words gives `[]`.""",
        ref="""
def wrap(text, width):
    if width < 1:
        raise ValueError("width must be at least 1")
    lines, line = [], ""
    for word in text.split():
        if line and len(line) + 1 + len(word) <= width:
            line += " " + word
        else:
            if line:
                lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines
""",
        tests="""
import pytest
from wrapping import wrap


def test_greedy():
    assert wrap("the quick brown fox jumps", 10) == ["the quick", "brown fox", "jumps"]


def test_long_word_and_empty():
    assert wrap("a extraordinary b", 5) == ["a", "extraordinary", "b"] and wrap("   ", 4) == []


def test_bad_width_raises():
    with pytest.raises(ValueError):
        wrap("hi", 0)
"""),
    "ct2-matmul": dict(module="matmul", spec="""
`multiply(a, b)` multiplies two matrices given as lists of rows. When the number of columns in `a` differs from
the number of rows in `b`, it raises `ValueError`. `identity(n)` returns the n by n identity matrix.""",
        ref="""
def multiply(a, b):
    if not a or not b or len(a[0]) != len(b):
        raise ValueError("shapes do not match")
    return [[sum(x * y for x, y in zip(row, col)) for col in zip(*b)] for row in a]


def identity(n):
    return [[1 if i == j else 0 for j in range(n)] for i in range(n)]
""",
        tests="""
import pytest
from matmul import identity, multiply


def test_multiply():
    assert multiply([[1, 2], [3, 4]], [[5, 6], [7, 8]]) == [[19, 22], [43, 50]]
    assert multiply([[1, 2, 3]], [[1], [2], [3]]) == [[14]]


def test_identity():
    m = [[2, 3], [4, 5]]
    assert identity(2) == [[1, 0], [0, 1]] and multiply(m, identity(2)) == m


def test_mismatch_raises():
    with pytest.raises(ValueError):
        multiply([[1, 2]], [[1, 2]])
"""),
    "ct2-calendar": dict(module="calendar_days", spec="""
`is_leap(year)` says whether a year is a leap year in the Gregorian calendar (divisible by 4, except centuries
not divisible by 400). `days_in_month(year, month)` returns the number of days in that month, with `month` from 1
to 12; any other month raises `ValueError`. Do not use the `calendar` or `datetime` modules.""",
        ref="""
def is_leap(year):
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def days_in_month(year, month):
    if not 1 <= month <= 12:
        raise ValueError("month must be 1 to 12")
    if month == 2:
        return 29 if is_leap(year) else 28
    return 30 if month in (4, 6, 9, 11) else 31
""",
        tests="""
import pytest
from calendar_days import days_in_month, is_leap


def test_leap_years():
    assert is_leap(2024) and is_leap(2000) and not is_leap(1900) and not is_leap(2023)


def test_days():
    assert [days_in_month(2023, m) for m in (1, 2, 4)] == [31, 28, 30] and days_in_month(2024, 2) == 29


def test_bad_month_raises():
    for m in (0, 13):
        with pytest.raises(ValueError):
            days_in_month(2024, m)
"""),
    "ct2-vowels": dict(module="vowels", spec="""
`vowel_counts(text)` returns a dict with the keys `"a"`, `"e"`, `"i"`, `"o"` and `"u"`, each the number of times
that vowel appears in `text`, upper and lower case alike. Every key is present, even with a count of 0.""",
        ref="""
def vowel_counts(text):
    low = text.lower()
    return {v: low.count(v) for v in "aeiou"}
""",
        tests="""
from vowels import vowel_counts


def test_counts():
    assert vowel_counts("Education is AUDIO") == {"a": 2, "e": 1, "i": 3, "o": 2, "u": 2}


def test_all_keys_present():
    assert vowel_counts("rhythm") == {"a": 0, "e": 0, "i": 0, "o": 0, "u": 0}


def test_empty():
    assert sum(vowel_counts("").values()) == 0
"""),
    "ct2-pairs": dict(module="pairs", spec="""
`pairs_summing_to(numbers, target)` returns every distinct pair of values `(a, b)` with `a <= b`, taken from two
different positions in `numbers`, whose sum is `target`. The list of pairs is sorted and holds no duplicates.""",
        ref="""
def pairs_summing_to(numbers, target):
    found = set()
    for i, a in enumerate(numbers):
        for b in numbers[i + 1:]:
            if a + b == target:
                found.add((min(a, b), max(a, b)))
    return sorted(found)
""",
        tests="""
from pairs import pairs_summing_to


def test_pairs():
    assert pairs_summing_to([1, 5, 3, 4, 2], 6) == [(1, 5), (2, 4)]


def test_no_duplicates_and_needs_two_positions():
    assert pairs_summing_to([3, 3, 3], 6) == [(3, 3)] and pairs_summing_to([3], 6) == []


def test_none():
    assert pairs_summing_to([], 1) == [] and pairs_summing_to([1, 2], 10) == []
"""),
    "ct2-csvrow": dict(module="csvrow", spec="""
`parse_row(line)` splits one comma-separated line into its fields. A field wrapped in double quotes may hold
commas, and two double quotes inside it stand for one. Spaces are kept as they are. An empty line gives `[""]`.
Do not use the `csv` module.""",
        ref="""
def parse_row(line):
    fields, cur, quoted, i = [], "", False, 0
    while i < len(line):
        c = line[i]
        if quoted:
            if c == '"' and i + 1 < len(line) and line[i + 1] == '"':
                cur += '"'
                i += 1
            elif c == '"':
                quoted = False
            else:
                cur += c
        elif c == '"':
            quoted = True
        elif c == ",":
            fields.append(cur)
            cur = ""
        else:
            cur += c
        i += 1
    fields.append(cur)
    return fields
""",
        tests='''
from csvrow import parse_row


def test_plain():
    assert parse_row("a,b, c") == ["a", "b", " c"] and parse_row("a,,b") == ["a", "", "b"]


def test_quoted():
    assert parse_row('1,"x, y",2') == ["1", "x, y", "2"] and parse_row('"say ""hi"""') == ['say "hi"']


def test_empty():
    assert parse_row("") == [""]
'''),
    "ct2-grades": dict(module="grades", spec="""
`letter_grade(score)` turns a score from 0 to 100 into a letter: 90 and up `"A"`, 80 up `"B"`, 70 up `"C"`, 60 up
`"D"`, otherwise `"F"`. A score outside 0 to 100 raises `ValueError`. `average_grade(scores)` gives the letter of
the mean of a list of scores; an empty list raises `ValueError`.""",
        ref="""
def letter_grade(score):
    if not 0 <= score <= 100:
        raise ValueError("score out of range")
    for cut, letter in ((90, "A"), (80, "B"), (70, "C"), (60, "D")):
        if score >= cut:
            return letter
    return "F"


def average_grade(scores):
    if not scores:
        raise ValueError("no scores")
    return letter_grade(sum(scores) / len(scores))
""",
        tests="""
import pytest
from grades import average_grade, letter_grade


def test_letters():
    assert [letter_grade(s) for s in (100, 90, 89.5, 80, 70, 60, 59, 0)] == list("AABBCDFF")


def test_average():
    assert average_grade([90, 70]) == "B"


def test_bad_input_raises():
    for bad in (lambda: letter_grade(101), lambda: letter_grade(-1), lambda: average_grade([])):
        with pytest.raises(ValueError):
            bad()
"""),
    "ct2-inventory": dict(module="inventory", spec="""
A class `Inventory` counts items by name. `add(name, qty)` adds `qty` of an item, `remove(name, qty)` takes it
away (removing more than is held raises `ValueError` and changes nothing; an item that reaches 0 is dropped),
`count(name)` gives how many are held (0 for an unknown item), and `items()` returns `(name, qty)` pairs sorted by
name. A `qty` of zero or less raises `ValueError` in both `add` and `remove`.""",
        ref="""
class Inventory:
    def __init__(self):
        self._stock = {}

    def add(self, name, qty):
        if qty <= 0:
            raise ValueError("qty must be positive")
        self._stock[name] = self._stock.get(name, 0) + qty

    def remove(self, name, qty):
        if qty <= 0 or qty > self._stock.get(name, 0):
            raise ValueError("bad qty")
        self._stock[name] -= qty
        if not self._stock[name]:
            del self._stock[name]

    def count(self, name):
        return self._stock.get(name, 0)

    def items(self):
        return sorted(self._stock.items())
""",
        tests="""
import pytest
from inventory import Inventory


def test_add_remove_count():
    inv = Inventory()
    inv.add("pen", 3)
    inv.add("cup", 1)
    inv.add("pen", 2)
    inv.remove("pen", 4)
    assert inv.count("pen") == 1 and inv.count("box") == 0 and inv.items() == [("cup", 1), ("pen", 1)]


def test_zero_drops_item():
    inv = Inventory()
    inv.add("a", 2)
    inv.remove("a", 2)
    assert inv.items() == []


def test_bad_quantities_raise():
    inv = Inventory()
    inv.add("a", 1)
    for bad in (lambda: inv.add("a", 0), lambda: inv.remove("a", 2), lambda: inv.remove("b", 1)):
        with pytest.raises(ValueError):
            bad()
    assert inv.count("a") == 1
"""),
    "ct2-binary": dict(module="binary", spec="""
`to_binary(n)` returns the binary digits of a whole number `n` of 0 or more as a string (`0` gives `"0"`); a
negative `n` raises `ValueError`. `from_binary(text)` reads such a string back into a number; an empty string or
any character other than 0 and 1 raises `ValueError`. Do not use `bin`, `format` or `int(text, 2)`.""",
        ref="""
def to_binary(n):
    if n < 0:
        raise ValueError("negative")
    digits = ""
    while True:
        digits = str(n % 2) + digits
        n //= 2
        if n == 0:
            return digits


def from_binary(text):
    if not text or any(c not in "01" for c in text):
        raise ValueError("not binary")
    value = 0
    for c in text:
        value = value * 2 + (c == "1")
    return value
""",
        tests="""
import pytest
from binary import from_binary, to_binary


def test_to_binary():
    assert [to_binary(n) for n in (0, 1, 2, 10, 255)] == ["0", "1", "10", "1010", "11111111"]


def test_round_trip():
    assert all(from_binary(to_binary(n)) == n for n in range(50)) and from_binary("0011") == 3


def test_bad_input_raises():
    for bad in (lambda: to_binary(-1), lambda: from_binary(""), lambda: from_binary("102")):
        with pytest.raises(ValueError):
            bad()
"""),
    "ct2-digits": dict(module="digits", spec="""
`digit_sum(n)` returns the sum of the decimal digits of a whole number, ignoring its sign. `digital_root(n)`
repeats `digit_sum` until one digit is left and returns it (`digital_root(0)` is 0).""",
        ref="""
def digit_sum(n):
    return sum(int(c) for c in str(abs(n)))


def digital_root(n):
    n = abs(n)
    while n >= 10:
        n = digit_sum(n)
    return n
""",
        tests="""
from digits import digit_sum, digital_root


def test_digit_sum():
    assert digit_sum(1234) == 10 and digit_sum(-505) == 10 and digit_sum(0) == 0


def test_digital_root():
    assert digital_root(9875) == 2 and digital_root(-38) == 2


def test_single_digit():
    assert digital_root(0) == 0 and digital_root(7) == 7
"""),
    "ct2-window": dict(module="window", spec="""
`moving_average(numbers, size)` returns the mean of each run of `size` consecutive numbers, in order, as floats.
A list shorter than `size` gives `[]`. A `size` below 1 raises `ValueError`.""",
        ref="""
def moving_average(numbers, size):
    if size < 1:
        raise ValueError("size must be at least 1")
    return [sum(numbers[i:i + size]) / size for i in range(len(numbers) - size + 1)]
""",
        tests="""
import pytest
from window import moving_average


def test_averages():
    assert moving_average([1, 2, 3, 4, 5], 3) == [2.0, 3.0, 4.0] and moving_average([4, 6], 1) == [4.0, 6.0]


def test_short_list():
    assert moving_average([1, 2], 3) == [] and moving_average([], 1) == []


def test_bad_size_raises():
    with pytest.raises(ValueError):
        moving_average([1, 2], 0)
"""),
    "ct2-colour": dict(module="colours", spec="""
`hex_to_rgb(text)` reads a colour like `"#ff8800"` or the short form `"#f80"` (each digit doubled), in upper or
lower case, into a tuple of three numbers from 0 to 255. Anything else raises `ValueError`. `rgb_to_hex(r, g, b)`
gives the long lower-case form; a value outside 0 to 255 raises `ValueError`.""",
        ref="""
import re


def hex_to_rgb(text):
    m = re.fullmatch(r"#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})", text)
    if not m:
        raise ValueError("not a colour")
    h = m.group(1)
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def rgb_to_hex(r, g, b):
    if not all(0 <= v <= 255 for v in (r, g, b)):
        raise ValueError("value out of range")
    return "#%02x%02x%02x" % (r, g, b)
""",
        tests="""
import pytest
from colours import hex_to_rgb, rgb_to_hex


def test_hex_to_rgb():
    assert hex_to_rgb("#ff8800") == (255, 136, 0) and hex_to_rgb("#F80") == (255, 136, 0)


def test_rgb_to_hex():
    assert rgb_to_hex(255, 136, 0) == "#ff8800" and rgb_to_hex(0, 0, 0) == "#000000"


def test_bad_input_raises():
    for bad in (lambda: hex_to_rgb("ff8800"), lambda: hex_to_rgb("#ff88"), lambda: hex_to_rgb("#gg0000"),
                lambda: rgb_to_hex(256, 0, 0)):
        with pytest.raises(ValueError):
            bad()
"""),
    "ct2-tally": dict(module="tally", spec="""
`winner(votes)` takes a list of names, one per vote, and returns the name with the most votes; on a tie it returns
the tied name that sorts first. No votes gives `None`. `results(votes)` returns `(name, count)` pairs, most votes
first and ties sorted by name.""",
        ref="""
from collections import Counter


def results(votes):
    return sorted(Counter(votes).items(), key=lambda p: (-p[1], p[0]))


def winner(votes):
    r = results(votes)
    return r[0][0] if r else None
""",
        tests="""
from tally import results, winner


def test_winner():
    assert winner(["b", "a", "b", "c"]) == "b"


def test_tie_and_empty():
    assert winner(["z", "y"]) == "y" and winner([]) is None


def test_results_order():
    assert results(["c", "a", "c", "b", "a"]) == [("a", 2), ("c", 2), ("b", 1)]
"""),
    "ct2-cart": dict(module="cart", spec="""
`line_total(price, qty)` is `price * qty`; a negative price or quantity raises `ValueError`. `cart_total(lines,
discount=0)` takes a list of `(price, qty)` pairs, adds up their line totals, takes off `discount` percent, and
rounds to 2 decimal places. A discount outside 0 to 100 raises `ValueError`.""",
        ref="""
def line_total(price, qty):
    if price < 0 or qty < 0:
        raise ValueError("negative price or qty")
    return price * qty


def cart_total(lines, discount=0):
    if not 0 <= discount <= 100:
        raise ValueError("discount out of range")
    return round(sum(line_total(p, q) for p, q in lines) * (100 - discount) / 100, 2)
""",
        tests="""
import pytest
from cart import cart_total, line_total


def test_line_total():
    assert line_total(2.5, 4) == 10


def test_cart_total():
    assert cart_total([(2.5, 4), (1.2, 3)]) == 13.6 and cart_total([(10, 3)], 15) == 25.5 and cart_total([]) == 0


def test_bad_input_raises():
    for bad in (lambda: line_total(-1, 1), lambda: cart_total([(1, 1)], 101), lambda: cart_total([(1, -2)])):
        with pytest.raises(ValueError):
            bad()
"""),
    "ct2-brackets": dict(module="brackets", spec="""
`is_balanced(text)` says whether every `(`, `[` and `{` in `text` is closed by its matching bracket in the right
order; other characters are ignored. `first_error(text)` returns the index of the first bracket that breaks the
balance (a closer with no match, or the earliest opener left unclosed), or `None` when it is balanced.""",
        ref="""
PAIRS = {")": "(", "]": "[", "}": "{"}


def first_error(text):
    stack = []
    for i, c in enumerate(text):
        if c in "([{":
            stack.append(i)
        elif c in PAIRS:
            if not stack or text[stack[-1]] != PAIRS[c]:
                return i
            stack.pop()
    return stack[0] if stack else None


def is_balanced(text):
    return first_error(text) is None
""",
        tests="""
from brackets import first_error, is_balanced


def test_balanced():
    assert is_balanced("f(a[1], {b: 2})") and is_balanced("")


def test_unbalanced():
    assert not is_balanced("(]") and not is_balanced("((") and not is_balanced(")")


def test_first_error():
    assert first_error("a(b]") == 3 and first_error("x((y)") == 1 and first_error("[]") is None
"""),
}

if __name__ == "__main__":
    ct.HERE = HERE
    ct.TASKS = TASKS
    ct.build()
