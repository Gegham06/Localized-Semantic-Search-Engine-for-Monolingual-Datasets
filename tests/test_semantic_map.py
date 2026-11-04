import json

import pytest

from localized_search import SemanticMap, get_stemmer, normalize


@pytest.fixture(scope="module")
def smap():
    return SemanticMap.default()


def stem(lang, w):
    return get_stemmer(lang).stem(normalize(w))


def test_every_default_concept_has_all_three_languages(smap):
    for cid in smap.concepts:
        for lang in ("hy", "ru", "en"):
            assert smap.terms(cid, lang), f"{cid} missing {lang}"


def test_synonym_expansion_russian(smap):
    exp = smap.expand(stem("ru", "магазины"), "ru")
    assert stem("ru", "лавка") in exp and stem("ru", "киоск") in exp
    assert stem("ru", "магазин") not in exp          # never returns itself


def test_eastern_western_armenian_lexical_variants(smap):
    # Eastern «մեքենա» must reach Western/literary «ինքնաշարժ» and colloquial «մաշին»
    exp = smap.expand(stem("hy", "մեքենաներ"), "hy")
    for w in ("ինքնաշարժ", "ավտո", "մաշին", "ավտոմեքենա"):
        assert stem("hy", w) in exp


def test_colloquial_loanwords_in_armenian(smap):
    exp = smap.expand(stem("hy", "խանութ"), "hy")
    assert stem("hy", "մագազին") in exp and stem("hy", "կրպակ") in exp
    exp = smap.expand(stem("hy", "առաքում"), "hy")
    assert stem("hy", "դոստավկա") in exp


def test_british_american_english_via_irregular(smap):
    assert smap.root("catalogue") == smap.root("catalog")


def test_not_cross_lingual_by_default(smap):
    exp = smap.expand(stem("ru", "доставка"), "ru")
    assert stem("en", "delivery") not in exp and stem("hy", "առաքում") not in exp


def test_cross_lingual_opt_in_has_lower_weight(smap):
    s = stem("ru", "доставка")
    same = smap.expand(s, "ru")
    cross = smap.expand(s, "ru", cross_lingual=True)
    assert stem("en", "delivery") in cross and stem("hy", "առաքում") in cross
    assert cross[stem("en", "delivery")] < max(same.values())


def test_unknown_word_has_no_expansion(smap):
    assert smap.expand("zzzzqq", "en") == {}


def test_custom_dictionary_roundtrip(tmp_path):
    m = SemanticMap()
    m.add_concept("bike", {"ru": ["велосипед", "байк"], "en": ["bicycle", "bike"]})
    path = tmp_path / "map.json"
    m.to_json(path)
    m2 = SemanticMap.from_json(path)
    assert stem("ru", "байки") in m2.expand(stem("ru", "велосипеды"), "ru")
    assert json.loads(path.read_text(encoding="utf-8"))["bike"]["en"] == ["bicycle", "bike"]


def test_rejects_multiword_terms_and_bad_language():
    m = SemanticMap()
    with pytest.raises(ValueError):
        m.add_concept("x", {"en": ["two words"]})
    with pytest.raises(ValueError):
        m.add_concept("x", {"de": ["wort"]})
