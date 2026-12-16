from localized_search import SearchEngine


def _engine():
    engine = SearchEngine()
    for i, text in enumerate(["car wash", "bike repair", "car repair", "phone case"]):
        engine.add_document(str(i), text)
    return engine


def _texts(hits):
    return {h.text for h in hits}


def test_excluded_phrase_removes_only_the_phrase():
    hits = _engine().search('car bike phone -"car repair"')
    assert _texts(hits) == {"car wash", "bike repair", "phone case"}


def test_exclusion_covers_synonyms():
    assert _texts(_engine().search("repair -automobile")) == {"bike repair"}


def test_exclusion_without_expansion_is_exact():
    hits = _engine().search("repair -automobile", expand=False)
    assert _texts(hits) == {"bike repair", "car repair"}
