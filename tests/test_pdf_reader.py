from app.services.pdf_reader import clean_text


def test_collapses_repeated_header_lines():
    assert clean_text("张三\n张三\nPython\n") == "张三\nPython"


def test_removes_empty_lines():
    assert clean_text("A\n\n\n\nB") == "A\nB"


def test_strips_surrounding_whitespace():
    assert clean_text("   \n  简历  \n   ") == "简历"