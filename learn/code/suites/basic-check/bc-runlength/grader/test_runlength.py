from runlength import decode, encode


def test_encode():
    assert encode("aaab") == "a3b1" and encode("abc") == "a1b1c1"


def test_decode_with_long_runs():
    assert decode("x12y1") == "x" * 12 + "y"


def test_round_trip_and_empty():
    text = "zzzzzzzzzzzqq r"
    assert decode(encode(text)) == text
    assert encode("") == "" and decode("") == ""
