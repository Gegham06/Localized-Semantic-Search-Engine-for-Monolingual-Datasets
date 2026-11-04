import pytest

from localized_search import get_stemmer, normalize

GROUPS = {
    "hy": [
        # Eastern & Western share the same case/number endings
        "ապրանք ապրանքը ապրանքի ապրանքներ ապրանքները ապրանքների ապրանքից ապրանքով",
        "խանութ խանութը խանութի խանութում խանութներ խանութներում",
        "առաքում առաքումը առաքման առաքումները",
        "մեքենա մեքենան մեքենայի մեքենաներ մեքենայով մեքենաները",
        "գին գինը գներ գները գնի գնով",       # irregular stem alternation
        "վճար վճարում վճարումների վճարման",
    ],
    "ru": [
        "товар товара товару товаром товары товаров товарами товарах",
        "доставка доставки доставку доставкой доставке",
        "оптовый оптовая оптовое оптовые оптового",
        "машина машины машину машиной",
        "скидка скидки скидку скидок",         # fleeting vowel genitive plural
        "акция акции акцию акций",
        "автомобиль автомобиля автомобили автомобилей автомобилями",
        "мебель мебели",
        "еда еды еде еду едой",                 # short root must not be blocked
    ],
    "en": [
        "product products",
        "ship shipping shipped shipment shipments",
        "price prices pricing priced",
        "store stores stored storing",
        "category categories",
        "box boxes",
        "catalog catalogue catalogs",           # British / American spelling
        "center centre centers",
        "pay paid payment payments paying",
        "order orders ordered ordering",
    ],
}


@pytest.mark.parametrize("lang,group", [(l, g) for l, gs in GROUPS.items() for g in gs])
def test_inflections_share_one_stem(lang, group):
    st = get_stemmer(lang)
    stems = {st.stem(normalize(w)) for w in group.split()}
    assert len(stems) == 1, f"{group!r} -> {stems}"


def test_distinct_words_keep_distinct_stems():
    st = get_stemmer("ru")
    assert st.stem("товар") != st.stem("склад")
    st = get_stemmer("hy")
    assert st.stem("ապրանք") != st.stem("խանութ")
    st = get_stemmer("en")
    assert st.stem("store") != st.stem("shop")


def test_short_words_are_not_over_stripped():
    assert get_stemmer("hy").stem("մեր") == "մեր"      # "our": stripping -եր would leave 1 letter
    assert get_stemmer("ru").stem("дом") == "дом"
    assert get_stemmer("en").stem("bus") == "bus"
    assert get_stemmer("en").stem("class") == "class"


def test_unsupported_language():
    with pytest.raises(ValueError):
        get_stemmer("de")
