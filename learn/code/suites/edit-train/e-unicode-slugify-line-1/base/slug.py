"""Slugs for URLs and file names."""
import re
import unicodedata


def slugify(text):
    """'Crème Brûlée!' -> 'creme-brulee'."""
    decomposed = unicodedata.normalize("NFKD", text)
    return re.sub(r"[^a-z0-9]+", "-", ascii_only.lower()).strip("-")
