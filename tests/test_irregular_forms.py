import pytest

from localized_search import get_stemmer


@pytest.mark.parametrize("lang, forms", [
    ("hy", ["տուն", "տան", "տներ", "տների"]),
    ("ru", ["день", "дня", "дней"]),
    ("ru", ["замок", "замки", "замков"]),
    ("en", ["business", "businesses"]),
])
def test_forms_share_a_stem(lang, forms):
    stemmer = get_stemmer(lang)
    assert len({stemmer.stem(f) for f in forms}) == 1


def test_news_is_not_new():
    stemmer = get_stemmer("en")
    assert stemmer.stem("news") != stemmer.stem("new")
