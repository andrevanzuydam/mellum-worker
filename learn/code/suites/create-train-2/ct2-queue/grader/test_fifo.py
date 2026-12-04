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
