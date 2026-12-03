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
