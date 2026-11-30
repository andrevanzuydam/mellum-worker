from filenames import guarded_filename


def test_ascii_titles():
    assert guarded_filename("Hello, World!") == "hello-world.txt"
    assert guarded_filename("  Q3 report -- final ", "pdf") == "q3-report-final.pdf"


def test_empty_title_falls_back():
    assert guarded_filename("???") == "untitled.txt"
