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
