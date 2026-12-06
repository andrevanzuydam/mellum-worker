"""Build create-train-3: twenty create-a-module tasks that parse or build text by more than one rule.

The basic check's three zero tasks (initials, runlength, temperature) have never passed in any round: across 108
sessions they broke on wrong output 28 times, a crash 19, and a string that does not parse 34. The base distill,
asked for each module in one reply, passed them 1 of 48. The training data so far is mostly numbers, lists and
small classes, with few modules that read text by several rules or write text in an exact format. These tasks give
the teacher that work to show: separators and spaces, upper and lower case, an exact output format, empty input
giving `""`, round trips between two functions, and strings that hold quotes.

They are training tasks, never eval: none is a basic-check function or a near-copy of one, and none repeats a
create-train or create-train-2 task. The build, wordings, project files and grader checks are create-train's own
(each grader green on its reference, red on the empty project).

    uv run python learn/code/suites/create-train-3/make_suite.py
"""
import importlib.util
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("ct_make", HERE.parent / "create-train" / "make_suite.py")
ct = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ct)

TASKS = {
    "ct3-version": dict(module="versions", spec="""
`parse_version(text)` reads a version such as `"1.4.2"`, `"v2.0"` or `" V3 "` into a tuple of three whole numbers:
a leading `v` in either case is dropped, spaces around it are ignored, and missing parts count as 0. Anything else,
such as `"1.x"`, `""` or four parts, raises `ValueError`. `compare_versions(a, b)` returns -1, 0 or 1 as version
`a` is older than, the same as or newer than `b`.""",
        ref="""
def parse_version(text):
    s = text.strip()
    if s[:1] in ("v", "V"):
        s = s[1:]
    parts = s.split(".")
    if not 1 <= len(parts) <= 3 or not all(p.isdigit() for p in parts):
        raise ValueError(f"not a version: {text!r}")
    nums = [int(p) for p in parts] + [0] * (3 - len(parts))
    return tuple(nums)


def compare_versions(a, b):
    x, y = parse_version(a), parse_version(b)
    return (x > y) - (x < y)
""",
        tests="""
import pytest
from versions import compare_versions, parse_version


def test_parse_forms():
    assert parse_version("1.4.2") == (1, 4, 2) and parse_version("v2.0") == (2, 0, 0)
    assert parse_version(" V3 ") == (3, 0, 0) and parse_version("10.0.11") == (10, 0, 11)


def test_bad_versions_raise():
    for bad in ("1.x", "", "1.2.3.4", "v", "1..2", "-1.0"):
        with pytest.raises(ValueError):
            parse_version(bad)


def test_compare():
    assert compare_versions("1.10", "1.9.9") == 1 and compare_versions("v1", "1.0.0") == 0
    assert compare_versions("0.9", "1") == -1
"""),
    "ct3-money": dict(module="money", spec="""
`format_money(cents)` writes a whole number of cents as dollars: a `$`, commas between thousands, and two decimal
places, so `123456` gives `"$1,234.56"`, `5` gives `"$0.05"` and `-250` gives `"-$2.50"`. `parse_money(text)`
reads that form back into cents; the commas are optional and spaces around the text are ignored. Text that is not
in that form raises `ValueError`.""",
        ref="""
import re

_MONEY = re.compile(r"(-?)\\$(\\d{1,3}(?:,\\d{3})*|\\d+)\\.(\\d{2})")


def format_money(cents):
    sign = "-" if cents < 0 else ""
    dollars, rest = divmod(abs(cents), 100)
    return f"{sign}${dollars:,}.{rest:02d}"


def parse_money(text):
    m = _MONEY.fullmatch(text.strip())
    if not m:
        raise ValueError(f"not money: {text!r}")
    cents = int(m.group(2).replace(",", "")) * 100 + int(m.group(3))
    return -cents if m.group(1) else cents
""",
        tests="""
import pytest
from money import format_money, parse_money


def test_format():
    assert format_money(123456) == "$1,234.56" and format_money(5) == "$0.05"
    assert format_money(-250) == "-$2.50" and format_money(100000000) == "$1,000,000.00"


def test_parse_round_trip():
    for cents in (0, 7, 99, 100, 123456, -250, 100000000):
        assert parse_money(format_money(cents)) == cents
    assert parse_money(" $1234.50 ") == 123450


def test_bad_text_raises():
    for bad in ("1.00", "$1.5", "$1,23.00", "$abc", ""):
        with pytest.raises(ValueError):
            parse_money(bad)
"""),
    "ct3-csvfield": dict(module="fields", spec='''
`quote_field(value)` prepares one value for a comma-separated line. When the value holds a comma, a double quote
or a newline, it is wrapped in double quotes and every double quote inside is doubled: `'say "hi"'` gives
`'"say ""hi"""'`. Any other value, the empty string included, is returned unchanged. `join_fields(values)` quotes
each value and joins them with commas.''',
        ref='''
def quote_field(value):
    if any(c in value for c in ',"\\n'):
        return '"' + value.replace('"', '""') + '"'
    return value


def join_fields(values):
    return ",".join(quote_field(v) for v in values)
''',
        tests='''
from fields import join_fields, quote_field


def test_plain_values_stay():
    assert quote_field("abc") == "abc" and quote_field("") == "" and quote_field("a b") == "a b"


def test_quoted_values():
    assert quote_field('say "hi"') == '"say ""hi"""'
    assert quote_field("a,b") == '"a,b"' and quote_field("two\\nlines") == '"two\\nlines"'
    assert quote_field('"') == '""""'


def test_join():
    assert join_fields(["x", "1,2", 'q"q', ""]) == 'x,"1,2","q""q",'
    assert join_fields([]) == ""
'''),
    "ct3-template": dict(module="template", spec="""
`fill(template, values)` replaces each `{name}` in the template with `str(values[name])`. A doubled brace stands
for itself: `{{` gives `{` and `}}` gives `}`. A name missing from `values` raises `KeyError`. A template with no
placeholders comes back unchanged. Do not use `str.format` or `string.Template`.""",
        ref="""
def fill(template, values):
    out = []
    i = 0
    while i < len(template):
        c = template[i]
        if template.startswith("{{", i) or template.startswith("}}", i):
            out.append(c)
            i += 2
        elif c == "{":
            end = template.index("}", i)
            out.append(str(values[template[i + 1:end]]))
            i = end + 1
        else:
            out.append(c)
            i += 1
    return "".join(out)
""",
        tests="""
import pytest
from template import fill


def test_placeholders():
    assert fill("Hi {name}, you are {age}.", {"name": "Ann", "age": 30}) == "Hi Ann, you are 30."
    assert fill("{a}{a}", {"a": "x"}) == "xx"


def test_doubled_braces_and_plain():
    assert fill("{{{x}}}", {"x": 1}) == "{1}" and fill("no fields", {}) == "no fields" and fill("", {}) == ""


def test_missing_name_raises():
    with pytest.raises(KeyError):
        fill("{who}", {})
"""),
    "ct3-words": dict(module="words", spec="""
`split_words(name)` breaks an identifier into lower-case words. Underscores, hyphens and spaces separate words, a
lower-case letter or digit followed by a capital starts a new word, and a run of capitals is one word, so
`"parseHTTPResponse"` gives `["parse", "http", "response"]` and `"user_id-2"` gives `["user", "id", "2"]`. Empty
pieces are dropped, so `""` and `"__"` give `[]`.""",
        ref="""
import re


def split_words(name):
    words = []
    for piece in re.split(r"[_\\- ]+", name):
        words += re.findall(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|\\d+", piece)
    return [w.lower() for w in words if w]
""",
        tests="""
from words import split_words


def test_camel_and_capitals():
    assert split_words("parseHTTPResponse") == ["parse", "http", "response"]
    assert split_words("XMLParser") == ["xml", "parser"] and split_words("getID") == ["get", "id"]


def test_separators():
    assert split_words("user_id-2") == ["user", "id", "2"] and split_words("big  red-Box") == ["big", "red", "box"]


def test_empty():
    assert split_words("") == [] and split_words("__") == []
"""),
    "ct3-ordinal": dict(module="ordinals", spec="""
`ordinal(n)` writes a whole number with its English suffix: `"1st"`, `"2nd"`, `"3rd"`, `"4th"`, and `"th"` for
11, 12 and 13 and anything ending in them (`"111th"`, `"212th"`), so `"21st"`, `"102nd"` and `"0th"`. A negative
number raises `ValueError`. `ordinals(items)` returns `["1st: a", "2nd: b", ...]` for the items in order.""",
        ref="""
def ordinal(n):
    if n < 0:
        raise ValueError("negative")
    if n % 100 in (11, 12, 13):
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def ordinals(items):
    return [f"{ordinal(i)}: {item}" for i, item in enumerate(items, 1)]
""",
        tests="""
import pytest
from ordinals import ordinal, ordinals


def test_suffixes():
    got = [ordinal(n) for n in (0, 1, 2, 3, 4, 11, 12, 13, 21, 22, 23, 101, 102, 111, 112, 212)]
    assert got == ["0th", "1st", "2nd", "3rd", "4th", "11th", "12th", "13th", "21st", "22nd", "23rd", "101st",
                   "102nd", "111th", "112th", "212th"]


def test_negative_raises():
    with pytest.raises(ValueError):
        ordinal(-1)


def test_list():
    assert ordinals(["a", "b"]) == ["1st: a", "2nd: b"] and ordinals([]) == []
"""),
    "ct3-plural": dict(module="plural", spec="""
`count_noun(count, noun)` writes a count and a noun, made plural unless the count is 1: `"1 cat"`, `"0 cats"`,
`"3 cats"`. A noun ending in `s`, `x`, `z`, `ch` or `sh` takes `es` (`"2 boxes"`), and one ending in a consonant
then `y` takes `ies` in place of the `y` (`"2 cities"`, but `"2 days"`). A negative count raises `ValueError`.""",
        ref="""
def _plural(noun):
    if noun.endswith(("s", "x", "z", "ch", "sh")):
        return noun + "es"
    if noun.endswith("y") and len(noun) > 1 and noun[-2] not in "aeiou":
        return noun[:-1] + "ies"
    return noun + "s"


def count_noun(count, noun):
    if count < 0:
        raise ValueError("negative count")
    return f"{count} {noun if count == 1 else _plural(noun)}"
""",
        tests="""
import pytest
from plural import count_noun


def test_regular():
    assert count_noun(1, "cat") == "1 cat" and count_noun(0, "cat") == "0 cats" and count_noun(3, "cat") == "3 cats"


def test_es_and_ies():
    assert count_noun(2, "box") == "2 boxes" and count_noun(2, "church") == "2 churches"
    assert count_noun(4, "bus") == "4 buses" and count_noun(2, "city") == "2 cities" and count_noun(2, "day") == "2 days"
    assert count_noun(1, "city") == "1 city"


def test_negative_raises():
    with pytest.raises(ValueError):
        count_noun(-2, "cat")
"""),
    "ct3-mask": dict(module="mask", spec="""
`mask_number(text)` hides all but the last four digits of a card or account number: every earlier digit becomes
`*`, and spaces and hyphens stay where they are, so `"4111 1111 1111 1234"` gives `"**** **** **** 1234"`. Text
with four digits or fewer comes back unchanged. Any character other than a digit, a space or a hyphen raises
`ValueError`.""",
        ref="""
def mask_number(text):
    if any(not (c.isdigit() or c in " -") for c in text):
        raise ValueError("bad character")
    to_hide = sum(c.isdigit() for c in text) - 4
    out = []
    for c in text:
        if c.isdigit() and to_hide > 0:
            out.append("*")
            to_hide -= 1
        else:
            out.append(c)
    return "".join(out)
""",
        tests="""
import pytest
from mask import mask_number


def test_masks_all_but_last_four():
    assert mask_number("4111 1111 1111 1234") == "**** **** **** 1234"
    assert mask_number("12-345-6789") == "**-***-6789" and mask_number("123456") == "**3456"


def test_short_stays():
    assert mask_number("1234") == "1234" and mask_number("") == "" and mask_number("1 2") == "1 2"


def test_bad_character_raises():
    for bad in ("1234 abcd", "12.34"):
        with pytest.raises(ValueError):
            mask_number(bad)
"""),
    "ct3-angle": dict(module="angles", spec="""
`parse_angle(text)` reads an angle written as degrees, minutes and seconds, such as `12°30'15"` or `45°0'0"S`,
into decimal degrees rounded to 4 places: degrees plus minutes over 60 plus seconds over 3600. A trailing `N` or
`E` keeps it positive, `S` or `W` makes it negative, and spaces anywhere are ignored. Minutes or seconds of 60 or
more, or any other form, raise `ValueError`.""",
        ref="""
import re

_DMS = re.compile(r"(\\d+)°(\\d+)'(\\d+(?:\\.\\d+)?)\\"([NSEW]?)")


def parse_angle(text):
    m = _DMS.fullmatch(text.replace(" ", ""))
    if not m:
        raise ValueError(f"not an angle: {text!r}")
    deg, mins, secs, hemi = int(m.group(1)), int(m.group(2)), float(m.group(3)), m.group(4)
    if mins >= 60 or secs >= 60:
        raise ValueError("minutes and seconds must be under 60")
    value = deg + mins / 60 + secs / 3600
    return round(-value if hemi in ("S", "W") else value, 4)
""",
        tests="""
import pytest
from angles import parse_angle


def test_values():
    assert parse_angle("12°30'15\\"") == 12.5042 and parse_angle("0°30'0\\"") == 0.5


def test_hemispheres_and_spaces():
    assert parse_angle("45°0'0\\"S") == -45.0 and parse_angle("10°15'0\\" W") == -10.25
    assert parse_angle(" 33° 55' 12\\" N ") == 33.92


def test_bad_raise():
    for bad in ("12°60'0\\"", "12°0'60\\"", "12 degrees", "", "12°30'15\\"Q"):
        with pytest.raises(ValueError):
            parse_angle(bad)
"""),
    "ct3-html": dict(module="escapes", spec="""
`escape(text)` makes text safe to put in HTML: `&` becomes `&amp;`, `<` becomes `&lt;`, `>` becomes `&gt;`, a
double quote becomes `&quot;` and a single quote becomes `&#39;`. `unescape(text)` turns those five back, and
leaves any other `&...;` as it is. `unescape(escape(s))` gives `s` back for any string. Do not use the `html`
module.""",
        ref="""
_PAIRS = [("&", "&amp;"), ("<", "&lt;"), (">", "&gt;"), ('"', "&quot;"), ("'", "&#39;")]


def escape(text):
    for raw, safe in _PAIRS:
        text = text.replace(raw, safe)
    return text


def unescape(text):
    for raw, safe in reversed(_PAIRS):
        text = text.replace(safe, raw)
    return text
""",
        tests="""
from escapes import escape, unescape


def test_escape():
    assert escape('<a href="x">Tom & Jerry\\'s</a>') == "&lt;a href=&quot;x&quot;&gt;Tom &amp; Jerry&#39;s&lt;/a&gt;"
    assert escape("") == "" and escape("plain") == "plain"


def test_unescape_leaves_others():
    assert unescape("&lt;b&gt; &copy; &amp;amp;") == "<b> &copy; &amp;"


def test_round_trip():
    for s in ("&amp;", "\\"'\\"", "a < b > c & d", "&lt;"):
        assert unescape(escape(s)) == s
"""),
    "ct3-clock": dict(module="clock", spec="""
`to_seconds(text)` reads a running time written as `"m:ss"` or `"h:mm:ss"`, such as `"2:05"` or `"1:02:03"`, into
a whole number of seconds; spaces around it are ignored. Minutes and seconds after the first part must be two
digits under 60, or it raises `ValueError`, as does any other form. `format_clock(seconds)` writes the short form:
`"m:ss"` under an hour, `"h:mm:ss"` from an hour up, so `65` gives `"1:05"` and `3723` gives `"1:02:03"`.""",
        ref="""
def to_seconds(text):
    parts = text.strip().split(":")
    if len(parts) not in (2, 3) or not all(p.isdigit() for p in parts):
        raise ValueError(f"not a time: {text!r}")
    if any(len(p) != 2 or int(p) >= 60 for p in parts[1:]):
        raise ValueError(f"not a time: {text!r}")
    total = 0
    for p in parts:
        total = total * 60 + int(p)
    return total


def format_clock(seconds):
    h, rest = divmod(seconds, 3600)
    m, s = divmod(rest, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"
""",
        tests="""
import pytest
from clock import format_clock, to_seconds


def test_to_seconds():
    assert to_seconds("2:05") == 125 and to_seconds(" 1:02:03 ") == 3723 and to_seconds("0:00") == 0


def test_format():
    assert format_clock(65) == "1:05" and format_clock(3723) == "1:02:03" and format_clock(0) == "0:00"
    assert format_clock(3600) == "1:00:00"


def test_bad_raise():
    for bad in ("2:5", "1:60", "1:2:3", "abc", "5", "1:00:00:00", ""):
        with pytest.raises(ValueError):
            to_seconds(bad)
"""),
    "ct3-table": dict(module="table", spec="""
`render(header, rows)` lays out a text table. Each column is as wide as its widest cell (header included), every
cell is padded with spaces on the right to that width, cells are joined with `" | "`, and the header is followed
by a line of `-` characters joined with `"-+-"` under each column. Cells are turned into text with `str`. The
result is the lines joined with newlines, with no trailing spaces removed and no final newline.""",
        ref="""
def render(header, rows):
    cells = [[str(c) for c in header]] + [[str(c) for c in row] for row in rows]
    widths = [max(len(r[i]) for r in cells) for i in range(len(header))]

    def line(row):
        return " | ".join(c.ljust(w) for c, w in zip(row, widths))

    rule = "-+-".join("-" * w for w in widths)
    return "\\n".join([line(cells[0]), rule] + [line(r) for r in cells[1:]])
""",
        tests="""
from table import render


def test_layout():
    out = render(["name", "qty"], [["apple", 3], ["fig", 12]])
    assert out == "name  | qty\\n------+----\\napple | 3  \\nfig   | 12 "


def test_header_only():
    assert render(["a", "bb"], []) == "a | bb\\n--+---"


def test_lines_are_equal_width():
    lines = render(["x"], [["longer cell"], [1]]).split("\\n")
    assert len({len(line) for line in lines}) == 1 and not render(["x"], []).endswith("\\n")
"""),
    "ct3-query": dict(module="query", spec="""
`parse_query(text)` reads a URL query string such as `"a=1&b=two+words&a=3"` into a dict from each key to the list
of its values in order. A `+` stands for a space, `%` and two hex digits stand for that character, a piece with no
`=` has the value `""`, and empty pieces are skipped, so `""` gives `{}`. Do not use `urllib`.""",
        ref="""
def _decode(s):
    s = s.replace("+", " ")
    out = []
    i = 0
    while i < len(s):
        if s[i] == "%" and i + 2 < len(s) + 1 and all(c in "0123456789abcdefABCDEF" for c in s[i + 1:i + 3]) \\
                and len(s[i + 1:i + 3]) == 2:
            out.append(chr(int(s[i + 1:i + 3], 16)))
            i += 3
        else:
            out.append(s[i])
            i += 1
    return "".join(out)


def parse_query(text):
    result = {}
    for piece in text.split("&"):
        if not piece:
            continue
        key, _, value = piece.partition("=")
        result.setdefault(_decode(key), []).append(_decode(value))
    return result
""",
        tests="""
from query import parse_query


def test_repeats_and_spaces():
    assert parse_query("a=1&b=two+words&a=3") == {"a": ["1", "3"], "b": ["two words"]}


def test_percent_and_bare_keys():
    assert parse_query("q=50%25+off&flag&x=%22hi%22") == {"q": ["50% off"], "flag": [""], "x": ['"hi"']}


def test_empty():
    assert parse_query("") == {} and parse_query("&&") == {}
"""),
    "ct3-ranges": dict(module="ranges", spec="""
`parse_ranges(text)` reads a list such as `"1-3, 5,7-8"` into the sorted list of whole numbers it names,
`[1, 2, 3, 5, 7, 8]`; spaces are ignored and a number named twice appears once. A range that runs backwards, or a
piece that is not a number or `a-b`, raises `ValueError`; `""` gives `[]`. `format_ranges(numbers)` writes the
shortest such text for a list of whole numbers, with runs of three or more as `a-b`: `[1, 2, 3, 5, 6]` gives
`"1-3,5,6"`.""",
        ref="""
def parse_ranges(text):
    found = set()
    s = text.replace(" ", "")
    if not s:
        return []
    for piece in s.split(","):
        lo, dash, hi = piece.partition("-")
        if not lo.isdigit() or (dash and not hi.isdigit()):
            raise ValueError(f"bad piece: {piece!r}")
        a, b = int(lo), int(hi) if dash else int(lo)
        if b < a:
            raise ValueError(f"backwards range: {piece!r}")
        found.update(range(a, b + 1))
    return sorted(found)


def format_ranges(numbers):
    nums = sorted(set(numbers))
    out, i = [], 0
    while i < len(nums):
        j = i
        while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
            j += 1
        if j - i >= 2:
            out.append(f"{nums[i]}-{nums[j]}")
        else:
            out.extend(str(n) for n in nums[i:j + 1])
        i = j + 1
    return ",".join(out)
""",
        tests="""
import pytest
from ranges import format_ranges, parse_ranges


def test_parse():
    assert parse_ranges("1-3, 5,7-8") == [1, 2, 3, 5, 7, 8] and parse_ranges("4,2-4") == [2, 3, 4]
    assert parse_ranges("") == []


def test_parse_bad():
    for bad in ("3-1", "a", "1-", "1,,2", "1-2-3"):
        with pytest.raises(ValueError):
            parse_ranges(bad)


def test_format():
    assert format_ranges([1, 2, 3, 5, 6]) == "1-3,5,6" and format_ranges([]) == ""
    assert format_ranges([9, 8, 7, 10, 1]) == "1,7-10" and parse_ranges(format_ranges([4, 5, 6, 9])) == [4, 5, 6, 9]
"""),
    "ct3-sentence": dict(module="sentences", spec="""
`tidy(text)` cleans up prose: runs of spaces become one space, spaces before `,`, `.`, `!` or `?` are removed,
leading and trailing spaces go, and the first letter of the text and of each word after a `.`, `!` or `?` is made
a capital; nothing else changes case. `" hello  world .  it works ! ok"` gives `"Hello world. It works! Ok"`, and
`""` gives `""`.""",
        ref="""
import re


def tidy(text):
    s = re.sub(r" +", " ", text).strip()
    s = re.sub(r" ([,.!?])", r"\\1", s)
    out, cap = [], True
    for c in s:
        if cap and c.isalpha():
            out.append(c.upper())
            cap = False
        else:
            out.append(c)
            if c in ".!?":
                cap = True
    return "".join(out)
""",
        tests="""
from sentences import tidy


def test_example():
    assert tidy(" hello  world .  it works ! ok") == "Hello world. It works! Ok"


def test_keeps_other_case_and_commas():
    assert tidy("the NASA plan , done?yes") == "The NASA plan, done?Yes" and tidy("a.b") == "A.B"


def test_empty_and_spaces():
    assert tidy("") == "" and tidy("   ") == ""
"""),
    "ct3-ini": dict(module="ini", spec="""
`parse_ini(text)` reads settings into a dict of sections, each a dict of keys to values. A line `[name]` starts a
section; a line `key = value` sets a key in the current section, with spaces around both stripped; a value
wrapped in double quotes keeps its inner spaces and loses the quotes. Blank lines and lines starting with `#` or
`;` are skipped. Keys before any section go in section `""`. A key set twice in one section, or any other line,
raises `ValueError`.""",
        ref="""
def parse_ini(text):
    result, section = {}, ""
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line[0] in "#;":
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip()
            result.setdefault(section, {})
            continue
        key, eq, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if not eq or not key:
            raise ValueError(f"bad line: {raw!r}")
        if len(value) >= 2 and value[0] == value[-1] == '"':
            value = value[1:-1]
        keys = result.setdefault(section, {})
        if key in keys:
            raise ValueError(f"duplicate key: {key}")
        keys[key] = value
    return result
""",
        tests="""
import pytest
from ini import parse_ini


def test_sections_and_values():
    text = "top = 1\\n[db]\\nhost = local host\\n# note\\n\\n; other\\nname = \\"  my db \\"\\n[web]\\nport=80"
    assert parse_ini(text) == {"": {"top": "1"}, "db": {"host": "local host", "name": "  my db "}, "web": {"port": "80"}}


def test_empty():
    assert parse_ini("") == {} and parse_ini("[a]") == {"a": {}}


def test_bad_raise():
    for bad in ("[a]\\nx=1\\nx=2", "just words", "= value"):
        with pytest.raises(ValueError):
            parse_ini(bad)
"""),
    "ct3-dates": dict(module="dates", spec="""
`parse_date(text)` reads a date in any of three forms into a `(year, month, day)` tuple: `"2026-03-07"`,
`"07/03/2026"` (day first) or `"7 Mar 2026"` (a three-letter month name in any case). Spaces around the text are
ignored. A month outside 1 to 12, a day outside 1 to 31, or any other form raises `ValueError`. Do not use
`datetime` or `time`.""",
        ref="""
import re

_MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]


def parse_date(text):
    s = text.strip()
    if m := re.fullmatch(r"(\\d{4})-(\\d{2})-(\\d{2})", s):
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    elif m := re.fullmatch(r"(\\d{2})/(\\d{2})/(\\d{4})", s):
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
    elif (m := re.fullmatch(r"(\\d{1,2}) ([A-Za-z]{3}) (\\d{4})", s)) and m.group(2).lower() in _MONTHS:
        d, mo, y = int(m.group(1)), _MONTHS.index(m.group(2).lower()) + 1, int(m.group(3))
    else:
        raise ValueError(f"not a date: {text!r}")
    if not 1 <= mo <= 12 or not 1 <= d <= 31:
        raise ValueError(f"not a date: {text!r}")
    return (y, mo, d)
""",
        tests="""
import pytest
from dates import parse_date


def test_three_forms():
    assert parse_date("2026-03-07") == (2026, 3, 7) and parse_date("07/03/2026") == (2026, 3, 7)
    assert parse_date(" 7 mar 2026 ") == (2026, 3, 7) and parse_date("31 DEC 1999") == (1999, 12, 31)


def test_out_of_range():
    for bad in ("2026-13-01", "2026-00-10", "32/01/2026", "0 Jan 2026"):
        with pytest.raises(ValueError):
            parse_date(bad)


def test_other_forms_raise():
    for bad in ("2026/03/07", "7 March 2026", "7 Xyz 2026", "", "03-07-2026"):
        with pytest.raises(ValueError):
            parse_date(bad)
"""),
    "ct3-numwords": dict(module="numwords", spec="""
`in_words(n)` writes a whole number from 0 to 999 in British English: `"zero"`, `"seven"`, `"forty-two"`,
`"one hundred"`, `"one hundred and five"`, `"nine hundred and ninety-nine"`. Tens and units are joined with a
hyphen, and `"and"` follows the hundreds when anything comes after them. A number outside 0 to 999 raises
`ValueError`.""",
        ref="""
_ONES = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve",
         "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]
_TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]


def _under_100(n):
    if n < 20:
        return _ONES[n]
    tens, ones = divmod(n, 10)
    return _TENS[tens] + (f"-{_ONES[ones]}" if ones else "")


def in_words(n):
    if not 0 <= n <= 999:
        raise ValueError("out of range")
    hundreds, rest = divmod(n, 100)
    if not hundreds:
        return _under_100(rest)
    head = f"{_ONES[hundreds]} hundred"
    return head + (f" and {_under_100(rest)}" if rest else "")
""",
        tests="""
import pytest
from numwords import in_words


def test_small():
    assert [in_words(n) for n in (0, 7, 13, 20, 42, 99)] == ["zero", "seven", "thirteen", "twenty", "forty-two",
                                                              "ninety-nine"]


def test_hundreds():
    assert in_words(100) == "one hundred" and in_words(105) == "one hundred and five"
    assert in_words(999) == "nine hundred and ninety-nine" and in_words(310) == "three hundred and ten"


def test_range():
    for bad in (-1, 1000):
        with pytest.raises(ValueError):
            in_words(bad)
"""),
    "ct3-sizes": dict(module="sizes", spec="""
`parse_size(text)` reads a size such as `"512"`, `"1.5 KB"` or `"2mb"` into a whole number of bytes: the number may
have a decimal part, the unit is `B`, `KB`, `MB` or `GB` in any case (none means bytes), each step is 1024, spaces
are allowed between and around them, and the result is rounded down. Anything else raises `ValueError`.
`format_size(n)` writes bytes in the largest unit that leaves a value of at least 1, with one decimal place and a
trailing `.0` dropped: `1536` gives `"1.5 KB"`, `1024` gives `"1 KB"`, `100` gives `"100 B"`.""",
        ref="""
import math
import re

_UNITS = ["B", "KB", "MB", "GB"]


def parse_size(text):
    m = re.fullmatch(r"\\s*(\\d+(?:\\.\\d+)?)\\s*([A-Za-z]*)\\s*", text)
    if not m or m.group(2).upper() not in _UNITS + [""]:
        raise ValueError(f"not a size: {text!r}")
    power = _UNITS.index(m.group(2).upper() or "B")
    return math.floor(float(m.group(1)) * 1024 ** power)


def format_size(n):
    power = 0
    while power < len(_UNITS) - 1 and n >= 1024 ** (power + 1):
        power += 1
    value = f"{n / 1024 ** power:.1f}"
    if value.endswith(".0"):
        value = value[:-2]
    return f"{value} {_UNITS[power]}"
""",
        tests="""
import pytest
from sizes import format_size, parse_size


def test_parse():
    assert parse_size("512") == 512 and parse_size("1.5 KB") == 1536 and parse_size(" 2mb ") == 2 * 1024 ** 2
    assert parse_size("1GB") == 1024 ** 3 and parse_size("0.3 B") == 0


def test_parse_bad():
    for bad in ("", "KB", "1.5 TB", "1,5 KB", "-1 KB", "1 K B"):
        with pytest.raises(ValueError):
            parse_size(bad)


def test_format():
    assert format_size(1536) == "1.5 KB" and format_size(1024) == "1 KB" and format_size(100) == "100 B"
    assert format_size(0) == "0 B" and format_size(5 * 1024 ** 3) == "5 GB"
"""),
    "ct3-tags": dict(module="tags", spec="""
`find_tags(text)` returns the hashtags in a post, in the order they first appear, in lower case and without the
`#`. A tag is a `#` at the start of the text or after a space, followed by one or more letters, digits or
underscores; it ends at the first other character. A `#` inside a word (`"a#b"`) or with nothing after it is not a
tag, and a tag that appears again in any case is listed once. `""` gives `[]`.""",
        ref="""
import re


def find_tags(text):
    seen = []
    for tag in re.findall(r"(?:^|(?<= ))#(\\w+)", text):
        tag = tag.lower()
        if tag not in seen:
            seen.append(tag)
    return seen
""",
        tests="""
from tags import find_tags


def test_tags_in_order():
    assert find_tags("#Python is fun #code_2026, really #python") == ["python", "code_2026"]


def test_not_tags():
    assert find_tags("a#b # #! email@x.com") == [] and find_tags("") == []


def test_ends_at_other_characters():
    assert find_tags("#one-two #three.four") == ["one", "three"]
"""),
}

if __name__ == "__main__":
    ct.HERE = HERE
    ct.TASKS = TASKS
    ct.build()
