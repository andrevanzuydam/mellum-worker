import pytest
from colours import hex_to_rgb, rgb_to_hex


def test_hex_to_rgb():
    assert hex_to_rgb("#ff8800") == (255, 136, 0) and hex_to_rgb("#F80") == (255, 136, 0)


def test_rgb_to_hex():
    assert rgb_to_hex(255, 136, 0) == "#ff8800" and rgb_to_hex(0, 0, 0) == "#000000"


def test_bad_input_raises():
    for bad in (lambda: hex_to_rgb("ff8800"), lambda: hex_to_rgb("#ff88"), lambda: hex_to_rgb("#gg0000"),
                lambda: rgb_to_hex(256, 0, 0)):
        with pytest.raises(ValueError):
            bad()
