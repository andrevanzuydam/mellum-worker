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
