from divisors import gcd, lcm


def test_gcd():
    assert gcd(12, 18) == 6 and gcd(-12, 18) == 6 and gcd(7, 0) == 7 and gcd(0, 0) == 0


def test_lcm():
    assert lcm(4, 6) == 12 and lcm(-4, 6) == 12


def test_lcm_zero():
    assert lcm(0, 5) == 0
