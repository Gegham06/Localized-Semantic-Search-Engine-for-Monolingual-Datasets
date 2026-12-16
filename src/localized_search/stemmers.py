"""Light rule-based stemmers for Armenian, Russian and English.

They are intentionally *conservative suffix strippers*: the goal is to map the
inflected forms of a business noun (``товар / товаров / товарами``) onto one
index key, not to produce dictionary lemmas.  Irregular forms are handled by the
lemma tables in ``data/irregular.json`` which can be extended by users.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Dict, Iterable, Optional, Sequence

from .normalize import ARMENIAN, CYRILLIC, LATIN

DATA_DIR = Path(__file__).parent / "data"


def load_irregular(path: Optional[Path] = None) -> Dict[str, Dict[str, str]]:
    path = Path(path) if path else DATA_DIR / "irregular.json"
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


class SuffixStemmer:
    """Iterative longest-suffix stripper with an irregular-form table."""

    suffixes: Sequence[str] = ()
    min_stem: int = 3
    max_passes: int = 3

    def __init__(self, irregular: Optional[Dict[str, str]] = None):
        self.irregular = dict(irregular or {})
        # longest first so that "ների" wins over "ի"
        self._ordered = sorted(set(self.suffixes), key=len, reverse=True)

    def _strip_once(self, word: str) -> Optional[str]:
        for suf in self._ordered:
            if word.endswith(suf) and len(word) - len(suf) >= self.min_stem:
                return word[: -len(suf)]
        return None

    def _finish(self, word: str) -> str:
        return word

    def _strip_all(self, word: str, use_irregular: bool = True) -> str:
        for _ in range(self.max_passes):
            nxt = self._strip_once(word)
            if nxt is None:
                break
            word = nxt
            # intermediate irregular form (e.g. Armenian գներ -> գին)
            if use_irregular and word in self.irregular:
                return self._strip_all(self.irregular[word], use_irregular=False)
        return self._finish(word)

    def stem(self, word: str) -> str:
        if word in self.irregular:
            return self._strip_all(self.irregular[word], use_irregular=False)
        return self._strip_all(word)


class ArmenianStemmer(SuffixStemmer):
    """Strips case/number/definiteness endings (Eastern and Western share them).

    Plural ``-ներ`` / ``-եր``, definite article ``-ը`` / ``-ն``, and the cases
    genitive/dative ``-ի``, ablative ``-ից``, instrumental ``-ով``,
    locative ``-ում``, plus the nominalisation ``-ման`` (առաքում -> առաքման).
    """

    suffixes = (
        "ներից", "ներով", "ներում", "ներին", "ների", "ները", "ներն", "ներ",
        "երից", "երով", "երում", "երին", "երի", "երը", "երն", "եր",
        "ից", "ով", "ում", "ին", "ման", "ի", "ը", "ն",
    )

    def _finish(self, word: str) -> str:
        # մեքենայի -> մեքենայ -> մեքենա (glide inserted before a vowel-initial ending)
        if word.endswith("յ") and len(word) > self.min_stem:
            word = word[:-1]
        return word


class RussianStemmer(SuffixStemmer):
    suffixes = (
        "ами", "ями", "ого", "его", "ому", "ему", "ыми", "ими", "ах", "ях",
        "ов", "ев", "ей", "ам", "ям", "ом", "ем", "ою", "ею", "ую", "юю",
        "ая", "яя", "ое", "ее", "ые", "ие", "ый", "ий", "ой", "ых", "их",
        "ы", "и", "а", "я", "о", "е", "у", "ю", "ь", "й",
    )
    min_stem = 2        # short roots matter: еда/еды, чай/чая
    max_passes = 2

    def _strip_all(self, word: str, use_irregular: bool = True) -> str:
        # One pass only for Russian: the endings above are single inflections.
        nxt = self._strip_once(word)
        return self._finish(nxt if nxt is not None else word)


class EnglishStemmer(SuffixStemmer):
    suffixes = ("ments", "ment", "ings", "ing", "ied", "ed", "ness")
    max_passes = 2

    def _strip_all(self, word: str, use_irregular: bool = True) -> str:
        if word == "news":          # not the plural of "new"
            return word
        w = word
        # plurals
        if w.endswith("ies") and len(w) - 3 >= 2:
            w = w[:-3] + "y"
        elif w.endswith(("sses", "xes", "ches", "shes", "zes")) and len(w) > 4:
            w = w[:-2]
        elif w.endswith("s") and not w.endswith(("ss", "us", "is")) and len(w) > 3:
            w = w[:-1]
        if w == "business":         # not "busy" + "-ness"
            return w
        # derivational / verbal endings (iterative: shipments -> shipment -> ship)
        for _ in range(self.max_passes):
            if w.endswith("ied") and len(w) - 3 >= 2:
                w = w[:-3] + "y"
                continue
            nxt = self._strip_once(w)
            if nxt is None:
                break
            w = nxt
            if len(w) > 3 and w[-1] == w[-2] and w[-1] not in "aeiouslz":
                w = w[:-1]  # shipp -> ship
        if w.endswith("e") and len(w) > 3:
            w = w[:-1]
        return w


_STEMMER_CLASSES = {ARMENIAN: ArmenianStemmer, CYRILLIC: RussianStemmer, LATIN: EnglishStemmer}


@lru_cache(maxsize=None)
def get_stemmer(lang: str) -> SuffixStemmer:
    """Return the shared default stemmer for ``lang`` (``hy``/``ru``/``en``)."""
    cls = _STEMMER_CLASSES.get(lang)
    if cls is None:
        raise ValueError(f"unsupported language: {lang!r}")
    return cls(load_irregular().get(lang, {}))


def build_stemmers(irregular: Optional[Dict[str, Dict[str, str]]] = None) -> Dict[str, SuffixStemmer]:
    irregular = irregular if irregular is not None else load_irregular()
    return {lang: cls(irregular.get(lang, {})) for lang, cls in _STEMMER_CLASSES.items()}
