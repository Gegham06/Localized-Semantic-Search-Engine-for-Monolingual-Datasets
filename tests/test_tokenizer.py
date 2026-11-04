from localized_search import Analyzer


def test_clean_token_array_russian():
    a = Analyzer()
    assert a.clean_tokens("Доставка товаров по городу и области!") == ["доставк", "товар", "город", "област"]


def test_clean_token_array_armenian_with_punctuation():
    a = Analyzer()
    # verjaket (։), comma (՝) and the ligature "և" (a stop word) are removed
    toks = a.clean_tokens("Ապրանքների առաքումը և վճարումը։ Գները՝ մատչելի")
    assert toks[:2] == ["ապրանք", "առաք"]
    assert "և" not in toks and "եւ" not in toks


def test_stopwords_keep_position_slots():
    a = Analyzer()
    toks = a.tokens("доставка по городу")
    assert [t.position for t in toks] == [0, 2]


def test_mixed_scripts_get_own_language():
    a = Analyzer()
    langs = {t.surface: t.lang for t in a.tokens("iPhone ապրանք товар")}
    assert langs == {"iphone": "en", "ապրանք": "hy", "товар": "ru"}


def test_hyphenated_compounds_stay_together():
    a = Analyzer()
    assert [t.surface for t in a.tokens("Ք-Մոլ mini-bar")] == ["ք-մոլ", "mini-bar"]


def test_empty_and_none():
    a = Analyzer()
    assert a.tokens("") == [] and a.tokens(None) == []
