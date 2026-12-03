from caesar import decrypt, encrypt


def test_shift_and_wrap():
    assert encrypt("abc xyz", 3) == "def abc"


def test_case_and_other_characters():
    assert encrypt("Hello, World!", 1) == "Ifmmp, Xpsme!"


def test_round_trip_with_large_and_negative_shifts():
    for shift in (29, -5):
        assert decrypt(encrypt("Mixed Case 42", shift), shift) == "Mixed Case 42"
