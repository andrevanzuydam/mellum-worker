from primes import is_prime, primes_up_to


def test_is_prime():
    assert [k for k in range(-3, 14) if is_prime(k)] == [2, 3, 5, 7, 11, 13]


def test_primes_up_to():
    assert primes_up_to(20) == [2, 3, 5, 7, 11, 13, 17, 19] and primes_up_to(2) == [2]


def test_below_two():
    assert primes_up_to(1) == [] and primes_up_to(-5) == []
