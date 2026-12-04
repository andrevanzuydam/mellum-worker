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
