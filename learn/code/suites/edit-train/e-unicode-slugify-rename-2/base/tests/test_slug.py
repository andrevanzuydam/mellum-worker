from filenames import guarded_filename
from slug import slugify


def test_slugify_strips_accents_and_compat_forms():
    assert slugify("Crème Brûlée") == "creme-brulee"
    assert slugify("  Ångström -- ﬁle ①  ") == "angstrom-file-1"
    assert slugify("---") == ""


def test_safe_filename_uses_slugs_for_unicode():
    assert guarded_filename("Crème Brûlée", "md") == "creme-brulee.md"
    assert guarded_filename("Smörgåsbord 2024") == "smorgasbord-2024.txt"


def test_safe_filename_keeps_ascii_behaviour():
    assert guarded_filename("Hello, World!") == "hello-world.txt"
    assert guarded_filename("  Q3 report -- final ", "pdf") == "q3-report-final.pdf"
    assert guarded_filename("???") == "untitled.txt"
    assert guarded_filename("日本") == "untitled.txt"
