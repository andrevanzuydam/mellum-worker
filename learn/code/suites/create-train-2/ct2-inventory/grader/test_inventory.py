import pytest
from inventory import Inventory


def test_add_remove_count():
    inv = Inventory()
    inv.add("pen", 3)
    inv.add("cup", 1)
    inv.add("pen", 2)
    inv.remove("pen", 4)
    assert inv.count("pen") == 1 and inv.count("box") == 0 and inv.items() == [("cup", 1), ("pen", 1)]


def test_zero_drops_item():
    inv = Inventory()
    inv.add("a", 2)
    inv.remove("a", 2)
    assert inv.items() == []


def test_bad_quantities_raise():
    inv = Inventory()
    inv.add("a", 1)
    for bad in (lambda: inv.add("a", 0), lambda: inv.remove("a", 2), lambda: inv.remove("b", 1)):
        with pytest.raises(ValueError):
            bad()
    assert inv.count("a") == 1
