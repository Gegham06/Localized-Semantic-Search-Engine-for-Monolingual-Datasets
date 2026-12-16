"""High level search API: query parsing, semantic expansion, ranking."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Mapping, Optional, Set, Tuple

from .index import SearchIndex
from .normalize import script_of
from .semantic_map import SemanticMap
from .tokenizer import Analyzer, Token

_QUERY_RE = re.compile(r'(-?)"([^"]*)"|(-?)(\S+)')

PHRASE_BONUS = 1.0
EXACT_BOOST = 1.0
FUZZY_WEIGHT = 0.3
FUZZY_CUTOFF = 80          # rapidfuzz similarity, 0-100
FUZZY_MIN_LENGTH = 4       # very short words produce too many false matches


@dataclass
class QueryTerm:
    stem: str
    lang: str
    surface: str
    offset: int = 0                           # position relative to the first term (phrases)
    alternatives: Dict[str, float] = field(default_factory=dict)  # stem -> weight (incl. the term)


@dataclass
class ParsedQuery:
    terms: List[QueryTerm] = field(default_factory=list)
    phrases: List[List[QueryTerm]] = field(default_factory=list)
    excluded: List[QueryTerm] = field(default_factory=list)
    excluded_phrases: List[List[QueryTerm]] = field(default_factory=list)


@dataclass
class SearchResult:
    doc_id: str
    score: float
    matched: Set[str]                  # stems that matched
    metadata: Dict[str, Any]
    text: str


class SearchEngine:
    """Indexes documents and answers semantic keyword / phrase queries.

    Query syntax: bare words are OR-ed (or AND-ed with ``match="all"``),
    ``"quoted phrases"`` must match consecutively (inflection- and
    synonym-tolerant), a leading ``-`` excludes documents containing that word (or, unless expansion is
    disabled, a synonym of it); ``-"a phrase"`` excludes only that phrase.
    """

    def __init__(
        self,
        semantic_map: Optional[SemanticMap] = None,
        analyzer: Optional[Analyzer] = None,
        index: Optional[SearchIndex] = None,
        cross_lingual: bool = False,
    ):
        self.analyzer = analyzer or Analyzer()
        self.semantic_map = semantic_map if semantic_map is not None else SemanticMap.default()
        self.index = index or SearchIndex()
        self.cross_lingual = cross_lingual

    # ---- indexing -----------------------------------------------------
    def add_document(self, doc_id: str, text: str, metadata: Optional[Mapping[str, Any]] = None) -> bool:
        tokens = self.analyzer.tokens(text)          # heavy work outside the index lock
        return self.index.upsert(str(doc_id), text, tokens, metadata)

    update_document = add_document

    def remove_document(self, doc_id: str) -> bool:
        return self.index.remove(str(doc_id))

    # ---- querying -----------------------------------------------------
    def _alternatives(self, tok: Token, expand: bool) -> Dict[str, float]:
        alts = {tok.stem: EXACT_BOOST}
        if expand and tok.lang in ("hy", "ru", "en"):
            for stem, w in self.semantic_map.expand(tok.stem, tok.lang, self.cross_lingual).items():
                alts.setdefault(stem, w)
        return alts

    def expand_query(self, query: str) -> Dict[str, Dict[str, float]]:
        """Debug helper: surface word -> {stem: weight} used for matching."""
        out = {}
        for t in self.analyzer.tokens(query):
            out[t.surface] = self._alternatives(t, True)
        return out

    def parse(self, query: str, expand: bool = True) -> ParsedQuery:
        pq = ParsedQuery()
        for m in _QUERY_RE.finditer(query or ""):
            neg = bool(m.group(1) or m.group(3))
            if m.group(2) is not None:                         # quoted phrase
                toks = self.analyzer.analyze(m.group(2))
                content = [t for t in toks if not t.stop]
                if not content:
                    continue
                base = content[0].position
                terms = [QueryTerm(t.stem, t.lang, t.surface, t.position - base, self._alternatives(t, expand))
                         for t in content]
                if len(terms) == 1:
                    (pq.excluded if neg else pq.terms).append(terms[0])
                else:
                    (pq.excluded_phrases if neg else pq.phrases).append(terms)
            else:
                for t in self.analyzer.tokens(m.group(4)):
                    qt = QueryTerm(t.stem, t.lang, t.surface, 0, self._alternatives(t, expand))
                    (pq.excluded if neg else pq.terms).append(qt)
        return pq

    def _phrase_matches(self, doc_id: str, phrase: List[QueryTerm]) -> bool:
        first = phrase[0]
        for stem0 in first.alternatives:
            starts = self.index.postings(stem0).get(doc_id)
            if not starts:
                continue
            for p in starts:
                ok = True
                for qt in phrase[1:]:
                    want = p + qt.offset
                    if not any(want in (self.index.postings(s).get(doc_id) or ()) for s in qt.alternatives):
                        ok = False
                        break
                if ok:
                    return True
        return False

    def _add_fuzzy(self, terms: List[QueryTerm]) -> None:
        """Give terms that match nothing their closest indexed stems (typo tolerance)."""
        try:
            from rapidfuzz import fuzz, process
        except ImportError as exc:
            raise RuntimeError('typo tolerance needs rapidfuzz: pip install -e ".[fuzzy]"') from exc
        vocabulary = self.index.vocabulary()
        for qt in terms:
            if len(qt.stem) < FUZZY_MIN_LENGTH or any(self.index.doc_freq(s) for s in qt.alternatives):
                continue
            same_script = [s for s in vocabulary if script_of(s) == qt.lang]
            for stem, _, _ in process.extract(qt.stem, same_script, scorer=fuzz.ratio,
                                              score_cutoff=FUZZY_CUTOFF, limit=3):
                qt.alternatives[stem] = FUZZY_WEIGHT

    def search(self, query: str, limit: int = 10, match: str = "any", expand: bool = True,
               fuzzy: bool = False) -> List[SearchResult]:
        if match not in ("any", "all"):
            raise ValueError("match must be 'any' or 'all'")
        pq = self.parse(query, expand)
        units: List[QueryTerm] = list(pq.terms)
        if fuzzy:
            self._add_fuzzy(units)
        if not units and not pq.phrases:
            return []

        # candidate documents
        candidates: Set[str] = set()
        for qt in units:
            for stem in qt.alternatives:
                candidates.update(self.index.postings(stem))
        for phrase in pq.phrases:
            for qt in phrase:
                for stem in qt.alternatives:
                    candidates.update(self.index.postings(stem))

        # exclusions
        for qt in pq.excluded:
            for stem in qt.alternatives:
                candidates.difference_update(self.index.postings(stem))

        results: List[SearchResult] = []
        for doc_id in candidates:
            if any(not self._phrase_matches(doc_id, ph) for ph in pq.phrases):
                continue
            if any(self._phrase_matches(doc_id, ph) for ph in pq.excluded_phrases):
                continue
            score, matched, hit_units = 0.0, set(), 0
            for qt in units:
                hit = False
                for stem, w in qt.alternatives.items():
                    s = self.index.bm25(stem, doc_id)
                    if s:
                        score += w * s
                        matched.add(stem)
                        hit = True
                hit_units += hit
            if match == "all" and hit_units < len(units):
                continue
            for ph in pq.phrases:
                for qt in ph:
                    for stem, w in qt.alternatives.items():
                        s = self.index.bm25(stem, doc_id)
                        if s:
                            score += w * s
                            matched.add(stem)
                score += PHRASE_BONUS
            entry = self.index.get(doc_id)
            if entry is None:      # removed concurrently
                continue
            results.append(SearchResult(doc_id, score, matched, entry.metadata, entry.text))
        results.sort(key=lambda r: (-r.score, r.doc_id))
        return results[:limit]
