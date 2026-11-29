"""The edit-train generator: one small, real change to working code, so the exercise is to find it and edit it."""
import ast
import importlib.util
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    "edit_train", Path(__file__).resolve().parents[1] / "suites" / "edit-train" / "make_suite.py")
edit_train = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(edit_train)

SOURCE = '''"""Docstring with 3 and < in it."""


def window(items, size):
    # keep the last few
    if size < 3 and items:
        return items[-size:]
    return items[len(items) - 1:]
'''


def _texts():
    return [new for _, new in edit_train.mutants(SOURCE)]


def test_each_mutant_is_one_change_that_still_parses():
    texts = _texts()
    assert texts, "no mutants"
    for new in texts:
        assert new != SOURCE
        ast.parse(new)


def test_mutants_cover_comparisons_numbers_arithmetic_and_logic():
    texts = _texts()
    assert any("size <= 3" in t for t in texts)
    assert any("size < 4" in t for t in texts)
    assert any("len(items) + 1" in t for t in texts)
    assert any("size < 3 or items" in t for t in texts)


def test_the_rest_of_the_file_is_kept_as_written():
    for new in _texts():
        assert "# keep the last few" in new
        assert '"""Docstring with 3 and < in it."""' in new
        changed = [a for a, b in zip(SOURCE.splitlines(), new.splitlines()) if a != b]
        assert len(changed) == 1, changed


def test_booleans_are_not_numbers():
    texts = [new for _, new in edit_train.mutants("def f():\n    return True\n")]
    assert all("2" not in t for t in texts)


def test_mutants_come_out_in_the_same_order_every_time():
    assert edit_train.mutants(SOURCE) == edit_train.mutants(SOURCE)


MODULE = '''"""Totals."""
import math
from decimal import Decimal


def total(items, limit):
    """Sum of the items, at most `limit`."""
    result = sum(items)
    if result > limit:
        result = limit
    return Decimal(math.floor(result))


def describe(items):
    return f"{len(items)} items"
'''


def test_missing_line_drops_one_statement_and_keeps_docstrings():
    out = edit_train.missing_lines(MODULE)
    assert out
    for what, new in out:
        ast.parse(new)
        assert '"""Sum of the items, at most `limit`."""' in new
        assert len(new.splitlines()) < len(MODULE.splitlines())
    assert any("if result > limit" not in new for _, new in out)


def test_missing_import_removes_an_import_the_code_uses():
    out = dict(edit_train.missing_imports(MODULE))
    assert any("import math\n" not in new and "math.floor" in new for new in out.values())
    assert all(new.count("import") == MODULE.count("import") - 1 for new in out.values())


def test_stub_keeps_signature_and_docstring_and_drops_the_body():
    out = dict(edit_train.stubs(MODULE))
    new = out["total"]
    assert "def total(items, limit):" in new and '"""Sum of the items, at most `limit`."""' in new
    assert "raise NotImplementedError" in new and "result = sum(items)" not in new
    assert 'return f"{len(items)} items"' in new
    ast.parse(new)


def test_rename_touches_names_and_exact_strings_only():
    src = 'from m import count_words\n__all__ = ["count_words"]\n# count_words here\nx = count_words_total\nprint(count_words("count_words!"))\n'
    new = edit_train.rename(src, "count_words", "tally_words")
    assert new == ('from m import tally_words\n__all__ = ["tally_words"]\n# count_words here\nx = count_words_total\n'
                   'print(tally_words("count_words!"))\n')


def test_new_names_come_from_a_verb_table_or_not_at_all():
    assert edit_train.new_name("count_words") == "tally_words"
    assert edit_train.new_name("parse_line") == "read_line"
    assert edit_train.new_name("main") is None
    assert edit_train.new_name("_private_helper") is None


def test_a_failing_test_name_becomes_a_plain_report():
    assert edit_train.report("grader_tests/test_paging.py::test_last_partial_page_is_counted_and_filled") == \
        "last partial page is counted and filled"
