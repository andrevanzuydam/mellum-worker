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
