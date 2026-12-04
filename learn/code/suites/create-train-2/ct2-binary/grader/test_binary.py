import pytest
from binary import from_binary, to_binary


def test_to_binary():
    assert [to_binary(n) for n in (0, 1, 2, 10, 255)] == ["0", "1", "10", "1010", "11111111"]


def test_round_trip():
    assert all(from_binary(to_binary(n)) == n for n in range(50)) and from_binary("0011") == 3


def test_bad_input_raises():
    for bad in (lambda: to_binary(-1), lambda: from_binary(""), lambda: from_binary("102")):
        with pytest.raises(ValueError):
            bad()
