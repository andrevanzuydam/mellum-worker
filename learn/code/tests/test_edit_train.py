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
