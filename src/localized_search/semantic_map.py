"""Knowledge-engineering layer: the linguistic semantic map.

A *concept* groups the words of one business idea in every supported language
(``delivery`` -> առաքում / доставка / delivery ...).  Words are stored by their
**stem**, so every inflected form reaches the same concept.  Dialect and register
variants (Eastern vs Western Armenian, colloquial loans, British vs American
English) are just additional terms of the same concept.
"""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Dict, Iterable, List, Mapping, Optional, Set

from .normalize import normalize
from .stemmers import DATA_DIR, SuffixStemmer, build_stemmers, load_irregular

SUPPORTED = ("hy", "ru", "en")


class SemanticMap:
    def __init__(
        self,
        concepts: Optional[Mapping[str, Mapping[str, Iterable[str]]]] = None,
        stemmers: Optional[Dict[str, SuffixStemmer]] = None,
    ):
        self.stemmers = stemmers if stemmers is not None else build_stemmers()
        self._terms: Dict[str, Dict[str, Set[str]]] = {}          # concept -> lang -> stems
        self._by_stem: Dict[str, Dict[str, Set[str]]] = {l: defaultdict(set) for l in SUPPORTED}
        self._raw: Dict[str, Dict[str, List[str]]] = {}
        for cid, langs in (concepts or {}).items():
            self.add_concept(cid, langs)

    # ---- construction -------------------------------------------------
    @classmethod
    def default(cls) -> "SemanticMap":
        return cls.from_json(DATA_DIR / "concepts.json")

    @classmethod
    def from_json(cls, path, irregular_path=None) -> "SemanticMap":
        with open(path, encoding="utf-8") as fh:
            concepts = json.load(fh)
        stemmers = build_stemmers(load_irregular(irregular_path)) if irregular_path else None
        return cls(concepts, stemmers)

    def to_json(self, path) -> None:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(self._raw, fh, ensure_ascii=False, indent=2, sort_keys=True)

    def add_concept(self, concept_id: str, terms_by_lang: Mapping[str, Iterable[str]]) -> None:
        raw = self._raw.setdefault(concept_id, {})
        stems = self._terms.setdefault(concept_id, {})
        for lang, words in terms_by_lang.items():
            if lang not in SUPPORTED:
                raise ValueError(f"unsupported language {lang!r} in concept {concept_id!r}")
            for word in words:
                word = normalize(word)
                if " " in word:      # multi-word expansions are not supported (single-token index)
                    raise ValueError(f"concept terms must be single words, got {word!r}")
                stem = self.stemmers[lang].stem(word)
                raw.setdefault(lang, [])
                if word not in raw[lang]:
                    raw[lang].append(word)
                stems.setdefault(lang, set()).add(stem)
                self._by_stem[lang][stem].add(concept_id)

    def add_synonyms(self, lang: str, words: Iterable[str], concept_id: Optional[str] = None) -> str:
        """Convenience: register a monolingual synonym group."""
        words = list(words)
        cid = concept_id or f"{lang}:{normalize(words[0])}"
        self.add_concept(cid, {lang: words})
        return cid

    # ---- lookup -------------------------------------------------------
    @property
    def concepts(self) -> List[str]:
        return sorted(self._terms)

    def concepts_for(self, stem: str, lang: str) -> Set[str]:
        return set(self._by_stem.get(lang, {}).get(stem, ()))

    def terms(self, concept_id: str, lang: Optional[str] = None) -> Set[str]:
        langs = self._terms.get(concept_id, {})
        if lang:
            return set(langs.get(lang, ()))
        return set().union(*langs.values()) if langs else set()

    def root(self, word: str, lang: Optional[str] = None) -> str:
        from .normalize import script_of
        word = normalize(word)
        lang = lang or script_of(word)
        stemmer = self.stemmers.get(lang)
        return stemmer.stem(word) if stemmer else word

    def expand(self, stem: str, lang: str, cross_lingual: bool = False) -> Dict[str, float]:
        """Related stems for ``stem`` with weights (excluding ``stem`` itself).

        Same-language synonyms get weight 0.6, other languages (only if
        ``cross_lingual``) get 0.4.
        """
        related: Dict[str, float] = {}
        for cid in self.concepts_for(stem, lang):
            for l, stems in self._terms[cid].items():
                if l != lang and not cross_lingual:
                    continue
                w = 0.6 if l == lang else 0.4
                for s in stems:
                    related[s] = max(related.get(s, 0.0), w)
        related.pop(stem, None)
        return related
