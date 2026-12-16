import pytest

from localized_search import SearchEngine

pytest.importorskip("rapidfuzz")


def _engine():
    engine = SearchEngine()
    engine.add_document("en", "Fast delivery service")
    engine.add_document("ru", "Продуктовый магазин")
    return engine


@pytest.mark.parametrize("query, expected", [("delivry", "en"), ("магзин", "ru")])
def test_typos(query, expected):
    hits = _engine().search(query, fuzzy=True)
    if expected:
        assert [h.doc_id for h in hits] == [expected]


def test_fuzzy_is_off_by_default():
    assert _engine().search("delivry") == []


def test_exact_match_is_not_widened():
    engine = _engine()
    engine.add_document("other", "deliverer")
    assert [h.doc_id for h in engine.search("delivery", fuzzy=True, expand=False)] == ["en"]
