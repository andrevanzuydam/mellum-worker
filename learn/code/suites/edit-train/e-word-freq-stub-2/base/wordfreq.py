"""Count word frequencies in a text file."""

import re
import sys
from collections import Counter

WORD = re.compile(r"[a-z0-9]+(?:'[a-z0-9]+)*")


def count_words(text):
    """Return [(word, count), ...], most frequent first."""
    words = WORD.findall(text.lower())
    return sorted(Counter(words).items(), key=lambda item: (-item[1], item[0]))


def main(argv=None):
    raise NotImplementedError


if __name__ == "__main__":
    main()
