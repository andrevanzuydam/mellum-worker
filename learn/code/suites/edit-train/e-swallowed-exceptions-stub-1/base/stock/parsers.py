"""Parse stock-movement records of the form 'SKU;QTY;WAREHOUSE'."""
from dataclasses import dataclass


class RecordError(ValueError):
    """A line that is not a valid stock-movement record."""


@dataclass
class Record:
    sku: str
    qty: int
    warehouse: str


def parse_record(line: str) -> Record:
    raise NotImplementedError
