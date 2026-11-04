"""Unicode normalisation shared by indexing and querying.

Both sides of the search pipeline MUST go through :func:`normalize` so that
spelling variants collapse to the same form.
"""
from __future__ import annotations

import re
import unicodedata

# Armenian in-word punctuation marks (emphasis, exclamation, question, apostrophe).
# They are written *over a vowel inside* the word (e.g. «ի՞նչ»), so they must be
# deleted rather than treated as separators, otherwise the word is split in two.
_ARMENIAN_INWORD_MARKS = dict.fromkeys(map(ord, "\u055a\u055b\u055c\u055e"))

# Classical (Mesropian, mostly Western Armenian) -> reformed orthography digraphs.
_ARMENIAN_ORTHOGRAPHY = (
    ("\u0565\u0582", "\u0587"),   # եւ -> և
    ("\u056b\u0582", "\u0575\u0578\u0582"),  # իւ -> յու
)

_CYRILLIC_YO = str.maketrans({"ё": "е", "Ё": "Е"})

ARMENIAN, CYRILLIC, LATIN, OTHER = "hy", "ru", "en", "other"


def script_of(text: str) -> str:
    """Return the language code implied by the dominant script of ``text``."""
    counts = {ARMENIAN: 0, CYRILLIC: 0, LATIN: 0}
    for ch in text:
        cp = ord(ch)
        if 0x0530 <= cp <= 0x058F or 0xFB13 <= cp <= 0xFB17:
            counts[ARMENIAN] += 1
        elif 0x0400 <= cp <= 0x052F:
            counts[CYRILLIC] += 1
        elif ch.isalpha() and cp < 0x0250:
            counts[LATIN] += 1
    best = max(counts, key=counts.get)
    return best if counts[best] else OTHER


def normalize(text: str) -> str:
    """Canonicalise ``text`` for matching.

    * NFKC (splits Armenian ligatures such as U+FB13, folds width variants)
    * Armenian classical->reformed orthography (``եւ``/``և`` and ``իւ``/``յու``)
    * removal of Armenian in-word punctuation marks
    * ``ё`` -> ``е`` (Russian)
    * case folding
    """
    text = unicodedata.normalize("NFKC", text)
    text = text.translate(_ARMENIAN_INWORD_MARKS)
    text = text.casefold()
    for old, new in _ARMENIAN_ORTHOGRAPHY:
        text = text.replace(old, new)
    text = text.translate(_CYRILLIC_YO)
    return re.sub(r"\s+", " ", text).strip()
