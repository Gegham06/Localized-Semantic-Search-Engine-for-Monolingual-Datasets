"""Thread-safe positional inverted index with BM25 statistics."""
from __future__ import annotations

import math
import threading
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Mapping, Optional, Set

from .tokenizer import Token


@dataclass
class DocEntry:
    doc_id: str
    text: str
    length: int                      # number of indexed (non-stop) tokens
    metadata: Dict[str, Any] = field(default_factory=dict)
    forms: Counter = field(default_factory=Counter)   # (stem, surface) -> count
    stems: Set[str] = field(default_factory=set)


class SearchIndex:
    """Inverted index: ``stem -> doc_id -> [positions]``.

    Concurrency model: the expensive work (tokenising/stemming) is done by the
    caller *before* :meth:`upsert`; the write lock is held only for the short
    dictionary mutation, so searches keep being served while the background
    worker applies updates (no service downtime).
    """

    def __init__(self, k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self._lock = threading.RLock()
        self._docs: Dict[str, DocEntry] = {}
        self._postings: Dict[str, Dict[str, List[int]]] = {}
        self._total_len = 0
        self._forms: Dict[str, Counter] = {}   # stem -> Counter(surface)  (root tracking)
        self.version = 0                       # bumped on every mutation

    # ---- mutation -----------------------------------------------------
    def upsert(self, doc_id: str, text: str, tokens: Iterable[Token], metadata: Optional[Mapping[str, Any]] = None) -> bool:
        """Insert or replace a document. Returns True if it already existed."""
        tokens = list(tokens)
        entry = DocEntry(doc_id, text, len(tokens), dict(metadata or {}))
        positions: Dict[str, List[int]] = {}
        for t in tokens:
            positions.setdefault(t.stem, []).append(t.position)
            entry.forms[(t.stem, t.surface)] += 1
        entry.stems = set(positions)
        with self._lock:
            existed = doc_id in self._docs
            if existed:
                self._remove_locked(doc_id)
            self._docs[doc_id] = entry
            self._total_len += entry.length
            for stem, pos in positions.items():
                self._postings.setdefault(stem, {})[doc_id] = pos
            for (stem, surface), n in entry.forms.items():
                self._forms.setdefault(stem, Counter())[surface] += n
            self.version += 1
            return existed

    def remove(self, doc_id: str) -> bool:
        with self._lock:
            if doc_id not in self._docs:
                return False
            self._remove_locked(doc_id)
            self.version += 1
            return True

    def _remove_locked(self, doc_id: str) -> None:
        entry = self._docs.pop(doc_id)
        self._total_len -= entry.length
        for stem in entry.stems:
            plist = self._postings.get(stem)
            if plist is not None:
                plist.pop(doc_id, None)
                if not plist:
                    del self._postings[stem]
        for (stem, surface), n in entry.forms.items():
            c = self._forms.get(stem)
            if c is not None:
                c[surface] -= n
                if c[surface] <= 0:
                    del c[surface]
                if not c:
                    del self._forms[stem]

    def clear(self) -> None:
        with self._lock:
            self._docs.clear(); self._postings.clear(); self._forms.clear()
            self._total_len = 0
            self.version += 1

    # ---- read access --------------------------------------------------
    def __len__(self) -> int:
        with self._lock:
            return len(self._docs)

    def __contains__(self, doc_id: str) -> bool:
        with self._lock:
            return doc_id in self._docs

    def doc_ids(self) -> List[str]:
        with self._lock:
            return sorted(self._docs)

    def get(self, doc_id: str) -> Optional[DocEntry]:
        with self._lock:
            return self._docs.get(doc_id)

    def doc_freq(self, stem: str) -> int:
        with self._lock:
            return len(self._postings.get(stem, ()))

    def postings(self, stem: str) -> Dict[str, List[int]]:
        with self._lock:
            return dict(self._postings.get(stem, {}))

    def vocabulary(self) -> List[str]:
        with self._lock:
            return list(self._postings)

    def surface_forms(self, stem: str) -> List[str]:
        """Word forms seen in the corpus for a root, most frequent first."""
        with self._lock:
            return [w for w, _ in self._forms.get(stem, Counter()).most_common()]

    def bm25(self, stem: str, doc_id: str) -> float:
        with self._lock:
            plist = self._postings.get(stem)
            if not plist or doc_id not in plist:
                return 0.0
            n, N = len(plist), len(self._docs)
            idf = math.log(1.0 + (N - n + 0.5) / (n + 0.5))
            tf = len(plist[doc_id])
            dl = self._docs[doc_id].length
            avgdl = (self._total_len / N) if N else 1.0
            norm = 1 - self.b + self.b * (dl / avgdl if avgdl else 1.0)
            return idf * tf * (self.k1 + 1) / (tf + self.k1 * norm)
