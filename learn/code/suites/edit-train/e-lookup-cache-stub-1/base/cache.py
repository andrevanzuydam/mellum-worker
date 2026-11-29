"""Memoising helpers."""
from collections import OrderedDict
from functools import wraps


def cached(maxsize=128):
    """Remember results by arguments, keeping at most `maxsize` entries (least recently used goes first)."""
    def decorate(fn):
        store = OrderedDict()

        @wraps(fn)
        def wrapper(*args, **kwargs):
            raise NotImplementedError

        wrapper.cache_clear = store.clear
        return wrapper
    return decorate
