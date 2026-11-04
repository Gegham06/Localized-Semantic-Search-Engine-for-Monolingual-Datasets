"""Phrase matching and ranking across dialect / morphology nuances."""
import pytest

from localized_search import SearchEngine

HY = {
    "h1": "Մեքենաների վաճառք և վերանորոգում Երևանում",             # Eastern: cars sale & repair
    "h2": "Ինքնաշարժների մեծածախ մատակարարում",                       # Western/literary: automobiles wholesale supply
    "h3": "Հագուստի խանութ՝ զեղչեր բոլոր ապրանքների համար",           # clothing store, discounts
    "h4": "Մթերքների առաքում տուն",                                    # food delivery home
    "h5": "Կահույքի պահեստ Գյումրիում",                                # furniture warehouse
}
RU = {
    "r1": "Оптовая доставка товаров по Армении",
    "r2": "Розничный магазин одежды со скидками",
    "r3": "Склад автомобилей и запчастей",
    "r4": "Ремонт машин и замена масла",
    "r5": "Курьерская доставка еды на дом",
}
EN = {
    "e1": "Wholesale delivery of goods across Armenia",
    "e2": "Retail clothing store with seasonal discounts",
    "e3": "Car repair and tyre replacement",
    "e4": "Furniture warehouse and shipping services",
    "e5": "Online catalogue of electronics",
}


@pytest.fixture(scope="module")
def hy(make_engine): return make_engine(HY)
@pytest.fixture(scope="module")
def ru(make_engine): return make_engine(RU)
@pytest.fixture(scope="module")
def en(make_engine): return make_engine(EN)


def ids(results): return [r.doc_id for r in results]


# ---- morphology -------------------------------------------------------
def test_armenian_inflected_query_matches_other_case_forms(hy):
    assert "h3" in ids(hy.search("ապրանք"))            # doc has ապրանքների (genitive plural)
    assert ids(hy.search("վերանորոգումը"))[0] == "h1"   # definite form -> doc has bare form


def test_russian_inflections(ru):
    assert ids(ru.search("товары"))[0] == "r1"         # doc has товаров
    assert ids(ru.search("доставку"))[:1] == ["r1"] or "r1" in ids(ru.search("доставку"))


def test_english_inflections(en):
    assert "e2" in ids(en.search("stores"))
    assert "e4" in ids(en.search("shipped"))


# ---- semantic expansion ----------------------------------------------
def test_armenian_eastern_query_finds_western_vocabulary(hy):
    got = ids(hy.search("մեքենա"))
    assert "h1" in got and "h2" in got                  # h2 only says ինքնաշարժ
    assert got.index("h1") < got.index("h2")            # exact term outranks synonym


def test_armenian_synonym_does_not_need_exact_word(hy):
    assert ids(hy.search("դոստավկա")) == ["h4"]         # colloquial loan -> առաքում


def test_russian_synonym(ru):
    assert "r4" in ids(ru.search("автомобиль ремонт"))
    assert ids(ru.search("магазин"))[0] == "r2"
    assert "r2" in ids(ru.search("акция"))              # акция ~ скидка


def test_english_british_american_spelling(en):
    assert "e5" in ids(en.search("catalog"))
    assert "e3" in ids(en.search("tire"))


def test_expansion_can_be_disabled(hy):
    assert ids(hy.search("ինքնաշարժ", expand=False)) == ["h2"]
    assert set(ids(hy.search("ինքնաշարժ"))) >= {"h1", "h2"}


def test_cross_lingual_is_opt_in(make_engine):
    docs = {"a": "Delivery of goods", "b": "Доставка товаров"}
    assert ids(make_engine(docs).search("доставка")) == ["b"]
    assert set(ids(make_engine(docs, cross_lingual=True).search("доставка"))) == {"a", "b"}


# ---- phrases ----------------------------------------------------------
def test_phrase_matches_across_inflection(ru):
    # query is nominative, doc has "оптовая доставка"; reversed order must not match
    assert ids(ru.search('"оптовая доставка"')) == ["r1"]
    assert ru.search('"доставка оптовая"') == []


def test_phrase_stopword_slots(make_engine):
    eng = make_engine({"1": "доставка по городу", "2": "доставка быстрая по городу", "3": "город доставка"})
    # a stop word written in the query occupies a slot: only doc 1 has exactly one word between
    assert ids(eng.search('"доставка по городу"', expand=False)) == ["1"]
    # without the stop word the two content words are not adjacent in doc 1
    assert eng.search('"доставка городу"', expand=False) == []
    # word order matters
    assert ids(eng.search('"город доставка"', expand=False)) == ["3"]
    assert eng.search('"доставка город"', expand=False) == []


def test_phrase_synonym_tolerant(en):
    # "automobile repair" ~ "car repair" through the concept map
    assert "e3" in ids(en.search('"automobile repair"'))
    assert en.search('"automobile repair"', expand=False) == []


def test_armenian_phrase_with_case_endings(hy):
    assert ids(hy.search('"մթերքի առաքում"')) == ["h4"]      # genitive in query, nominative in doc


def test_single_word_quotes_behave_like_term(hy):
    assert ids(hy.search('"պահեստ"')) == ["h5"]


# ---- operators --------------------------------------------------------
def test_exclusion(ru):
    got = ids(ru.search("доставка -еда"))
    assert "r1" in got and "r5" not in got


def test_match_all(en):
    assert ids(en.search("furniture shipping", match="all")) == ["e4"]
    assert "e4" in ids(en.search("furniture camera"))          # OR by default
    assert en.search("furniture camera", match="all") == []


def test_invalid_match_mode(en):
    with pytest.raises(ValueError):
        en.search("x", match="some")


def test_empty_and_stopword_only_queries(en):
    assert en.search("") == [] and en.search("the of and") == [] and en.search("zzzzqqq") == []


def test_limit_and_stable_order(en):
    assert len(en.search("store warehouse car", limit=2)) == 2


# ---- mutation ---------------------------------------------------------
def test_update_and_remove_document(make_engine):
    eng = make_engine({"1": "оптовая доставка", "2": "розничный магазин"})
    assert ids(eng.search("доставка")) == ["1"]
    assert eng.add_document("1", "ремонт машин") is True       # replaced
    assert eng.search("доставка") == []
    assert ids(eng.search("ремонт")) == ["1"]
    assert eng.remove_document("2") and not eng.remove_document("2")
    assert eng.search("магазин") == []
    assert len(eng.index) == 1


def test_root_tracking_reports_surface_forms(make_engine):
    eng = make_engine({"1": "товары и товаров много", "2": "товарами"})
    forms = eng.index.surface_forms(eng.analyzer.stem_word("товар"))
    assert set(forms) == {"товары", "товаров", "товарами"}
    eng.remove_document("2")
    assert set(eng.index.surface_forms(eng.analyzer.stem_word("товар"))) == {"товары", "товаров"}


def test_orthography_variants_match(make_engine):
    # classical (Western) spelling in the document, reformed spelling in the query
    eng = make_engine({"w": "ծառայութիւն եւ ապրանք"})
    assert ids(eng.search("ծառայություն", expand=False)) == ["w"]
    assert ids(eng.search("և", expand=False)) == []             # stop word only
