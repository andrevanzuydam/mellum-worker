from slugs import slugify


def test_title():
    assert slugify("Hello, World!") == "hello-world"


def test_runs_and_ends():
    assert slugify("  --Python 3.13 -- notes  ") == "python-3-13-notes"


def test_empty():
    assert slugify("") == "" and slugify("!!!") == ""
