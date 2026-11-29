"""Render a list of dicts as a Markdown table."""

import json
import sys


def _numeric(values):
    present = [v for v in values if v is not None]
    return bool(present) and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in present)


def _cell(value):
    return "" if value is None else str(value).replace("|", "\\|")


def _rule(width, side):
    if side == "right":
        return "-" * (width - 1) + ":"
    if side == "center":
        return ":" + "-" * (width - 2) + ":"
    return ":" + "-" * (width - 1)


def _pad(text, width, side):
    if side == "right":
        return text.rjust(width)
    if side == "center":
        return text.center(width)
    return text.ljust(width)


def render(rows, align=None):
    """Return the Markdown table for `rows` (a list of dicts) as a string ending in a newline."""
    raise NotImplementedError

if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as handle:
        print(render(json.load(handle)), end="")
