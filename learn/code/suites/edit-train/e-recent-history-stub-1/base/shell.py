"""A toy shell that remembers what was typed."""
from history import History


def run(lines, history: History):
    raise NotImplementedError


def last_command(history: History):
    items = history.recent(1)
    return items[0] if items else None
