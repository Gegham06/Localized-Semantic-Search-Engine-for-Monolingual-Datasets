"""Tokenisation and analysis: raw text -> clean token arrays."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Dict, FrozenSet, Iterable, List, Optional

from .normalize import normalize, script_of, OTHER
from .stemmers import DATA_DIR, SuffixStemmer, build_stemmers

# Letters/digits (Unicode aware); internal hyphen/apostrophe keep compounds together.
_TOKEN_RE = re.compile(r"[^\W_]+(?:[\-\u058a'\u2019][^\W_]+)*", re.UNICODE)


@dataclass(frozen=True)
class Token:
    surface: str   # normalised word as written
    stem: str      # index key
    lang: str      # hy / ru / en / other
    position: int  # index among ALL words (stop words keep their slot)
    stop: bool = False


def load_stopwords(path=None) -> Dict[str, FrozenSet[str]]:
    with open(path or DATA_DIR / "stopwords.json", encoding="utf-8") as fh:
        raw = json.load(fh)
    return {lang: frozenset(normalize(w) for w in words) for lang, words in raw.items()}


class Analyzer:
    """Turns text into :class:`Token` objects.

    The same analyzer instance must be used for documents and queries.
    """

    def __init__(
        self,
        stemmers: Optional[Dict[str, SuffixStemmer]] = None,
        stopwords: Optional[Dict[str, Iterable[str]]] = None,
        remove_stopwords: bool = True,
    ):
        self.stemmers = stemmers if stemmers is not None else build_stemmers()
        sw = stopwords if stopwords is not None else load_stopwords()
        self.stopwords = {k: frozenset(normalize(w) for w in v) for k, v in sw.items()}
        self.remove_stopwords = remove_stopwords

    def stem_word(self, word: str, lang: Optional[str] = None) -> str:
        word = normalize(word)
        lang = lang or script_of(word)
        stemmer = self.stemmers.get(lang)
        return stemmer.stem(word) if stemmer else word

    def analyze(self, text: str) -> List[Token]:
        """All tokens, stop words included (flagged), with stable positions."""
        out: List[Token] = []
        for pos, match in enumerate(_TOKEN_RE.finditer(normalize(text or ""))):
            word = match.group(0)
            lang = script_of(word)
            stemmer = self.stemmers.get(lang)
            stem = stemmer.stem(word) if stemmer else word
            stop = word in self.stopwords.get(lang, ())
            out.append(Token(word, stem, lang, pos, stop))
        return out

    def tokens(self, text: str) -> List[Token]:
        toks = self.analyze(text)
        return [t for t in toks if not t.stop] if self.remove_stopwords else toks

    def clean_tokens(self, text: str) -> List[str]:
        """Clean token array: stems of non-stop-words, in order."""
        return [t.stem for t in self.tokens(text)]
