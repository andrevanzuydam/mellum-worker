from digits import digit_sum, digital_root


def test_digit_sum():
    assert digit_sum(1234) == 10 and digit_sum(-505) == 10 and digit_sum(0) == 0


def test_digital_root():
    assert digital_root(9875) == 2 and digital_root(-38) == 2


def test_single_digit():
    assert digital_root(0) == 0 and digital_root(7) == 7
