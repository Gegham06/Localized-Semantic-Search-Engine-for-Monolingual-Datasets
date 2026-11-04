import pytest

from localized_search import normalize, script_of


def test_armenian_ligature_and_classical_spelling_collapse():
    # U+0587 (ligature), classical "եւ" and a decomposed form must be identical
    assert normalize("\u0587") == normalize("\u0565\u0582") == "\u0587"


def test_armenian_classical_digraph_ius():
    # Western/classical ծառայութիւն == Eastern/reformed ծառայություն
    assert normalize("ծառայութիւն") == normalize("ծառայություն")


def test_armenian_case_folding():
    assert normalize("ԱՊՐԱՆՔ") == "ապրանք"


def test_armenian_inword_marks_do_not_split_words():
    assert normalize("ի՞նչ") == "ինչ"


def test_russian_yo_folding_and_case():
    assert normalize("ЁЛКА Платёж") == "елка платеж"


def test_whitespace_collapsed():
    assert normalize("  a \t\n b ") == "a b"


@pytest.mark.parametrize("text,lang", [
    ("ապրանք", "hy"), ("товар", "ru"), ("product", "en"), ("12345", "other"),
])
def test_script_detection(text, lang):
    assert script_of(text) == lang
