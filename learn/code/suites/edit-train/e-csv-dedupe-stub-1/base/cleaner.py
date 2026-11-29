"""Clean a CSV export of customer records."""

import csv
import sys
from datetime import datetime


def dedupe(in_path, out_path, key="id", stamp="updated_at"):
    """Write `in_path` to `out_path` with one row per `key`, keeping the row with the newest `stamp`."""
    raise NotImplementedError


if __name__ == "__main__":
    dedupe(sys.argv[1], sys.argv[2])
