import pytest
from plural import count_noun


def test_regular():
    assert count_noun(1, "cat") == "1 cat" and count_noun(0, "cat") == "0 cats" and count_noun(3, "cat") == "3 cats"


def test_es_and_ies():
    assert count_noun(2, "box") == "2 boxes" and count_noun(2, "church") == "2 churches"
    assert count_noun(4, "bus") == "4 buses" and count_noun(2, "city") == "2 cities" and count_noun(2, "day") == "2 days"
    assert count_noun(1, "city") == "1 city"


def test_negative_raises():
    with pytest.raises(ValueError):
        count_noun(-2, "cat")
