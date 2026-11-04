import pytest

from localized_search import SearchEngine


@pytest.fixture(scope="session")
def make_engine():
    def _make(docs, **kw):
        eng = SearchEngine(**kw)
        for doc_id, text in docs.items():
            eng.add_document(doc_id, text)
        return eng
    return _make
