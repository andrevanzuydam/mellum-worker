"""The held-out OpenCodeReasoning check reads a statement's examples, takes the answer's code and runs it on them."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from ocr_eval import answer_code, examples, many_answers, passes, same_output  # noqa: E402

CODEFORCES = """Find the pair.
Input

The first line contains n (2 <= n <= 10^6).

Output

Print two integers i and j.

Examples

Input


5
2 4 8 3 6


Output


1 2


Input


3
5 2 11


Output


2 3

Note

In the first test the answer is obvious.
"""

CODECHEF = """Sort them.
Input
The first line contains T.

Output
For each test case print the array.

Example
Input:
2
2
3 2

Output:
2 3
2 10 5


Explanation
Example case 1.
"""

ATCODER = """Add them.
-----Constraints-----
 - 1 <= A <= 9
-----Input-----
A B
-----Output-----
Print A+B.
-----Sample Input-----
1 2
-----Sample Output-----
3
"""


def test_examples_reads_each_input_and_output_after_the_examples_heading():
    assert examples(CODEFORCES) == [("5\n2 4 8 3 6", "1 2"), ("3\n5 2 11", "2 3")]


def test_examples_reads_colon_headers_and_stops_at_the_explanation():
    assert examples(CODECHEF) == [("2\n2\n3 2", "2 3\n2 10 5")]


def test_examples_reads_dashed_sample_headers():
    assert examples(ATCODER) == [("1 2", "3")]


def test_a_statement_without_examples_gives_none():
    assert examples("Just a story, no samples.") == []


def test_many_answers_flags_problems_that_accept_any_valid_output():
    assert many_answers("If there are multiple answers, you can print any.")
    assert many_answers("you can output any of them")
    assert not many_answers(CODEFORCES.replace("Note", ""))


def test_same_output_ignores_whitespace_layout_but_not_tokens():
    assert same_output("0 0 8\n 0 7 \n\n", "0 0 8\n0 7")
    assert not same_output("1 2", "2 1")


def test_answer_code_takes_the_last_python_block_after_thinking():
    text = "```python\nprint('draft')\n```\n</think>\n\nHere:\n```python\nprint(1)\n```\nand\n```python\nprint(2)\n```"
    assert answer_code(text) == "print(2)"
    assert answer_code("</think>\n\nno code here") is None


def test_passes_runs_the_code_on_every_example(tmp_path):
    code = "a, b = map(int, input().split())\nprint(a + b)"
    assert passes(code, [("1 2", "3"), ("4 5", "9")], tmp_path)
    assert not passes(code, [("1 2", "3"), ("4 5", "10")], tmp_path)
    assert not passes("while True: pass", [("1 2", "3")], tmp_path, timeout=1)


def test_a_problem_qualifies_only_when_the_teachers_answer_passes_its_samples(tmp_path):
    from ocr_eval import qualifies
    good = "</think>\n\n```python\na, b = map(int, input().split())\nprint(a + b)\n```"
    assert qualifies(ATCODER, good, tmp_path)
    assert not qualifies(ATCODER, good.replace("a + b", "a * b"), tmp_path)
    assert not qualifies(CODEFORCES + "\nIf there are multiple answers, print any.", good, tmp_path)
