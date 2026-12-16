"""Background worker that keeps the index in sync with an inventory source.

Supported sources
* a ``.json`` file (list of records, or ``{"items": [...]}``)
* a ``.jsonl`` file (one record per line)
* a ``.csv`` file with a header row
* a directory of ``.txt`` files (document id = file stem)

Each poll computes a content hash per record, so only added / modified /
removed records are re-tokenised.  A source that is unreadable or half written
(invalid JSON, empty file) is skipped and the previous index keeps serving.
"""
from __future__ import annotations

import csv
import hashlib
import json
import logging
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

from .engine import SearchEngine

log = logging.getLogger(__name__)


class SourceError(Exception):
    """Source could not be read right now (e.g. mid-write)."""


@dataclass
class ChangeSet:
    added: List[str] = field(default_factory=list)
    updated: List[str] = field(default_factory=list)
    removed: List[str] = field(default_factory=list)
    error: Optional[str] = None

    def __bool__(self) -> bool:
        return bool(self.added or self.updated or self.removed)


class InventoryWatcher:
    def __init__(
        self,
        source,
        engine: SearchEngine,
        interval: float = 1.0,
        id_field: str = "id",
        text_fields: Optional[Sequence[str]] = None,
        on_change: Optional[Callable[[ChangeSet], None]] = None,
    ):
        self.source = Path(source)
        self.engine = engine
        self.interval = interval
        self.id_field = id_field
        self.text_fields = list(text_fields) if text_fields else None
        self.on_change = on_change
        self._hashes: Dict[str, str] = {}
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._poll_lock = threading.Lock()
        self.last_error: Optional[str] = None

    # ---- reading ------------------------------------------------------
    def _load(self) -> Dict[str, Dict[str, Any]]:
        src = self.source
        try:
            if src.is_dir():
                recs = [{"id": p.stem, "text": p.read_text(encoding="utf-8")}
                        for p in sorted(src.glob("*.txt"))]
                id_field = "id"
            else:
                raw = src.read_text(encoding="utf-8-sig")
                if not raw.strip():
                    raise SourceError(f"{src} is empty")
                suffix = src.suffix.lower()
                id_field = self.id_field
                if suffix == ".json":
                    data = json.loads(raw)
                    recs = data.get("items", []) if isinstance(data, dict) else data
                elif suffix == ".jsonl":
                    recs = [json.loads(line) for line in raw.splitlines() if line.strip()]
                elif suffix == ".csv":
                    recs = list(csv.DictReader(raw.splitlines()))
                else:
                    raise SourceError(f"unsupported source type: {suffix}")
        except (OSError, ValueError) as exc:          # includes json.JSONDecodeError
            raise SourceError(str(exc)) from exc
        if not isinstance(recs, list):
            raise SourceError("source must contain a list of records")
        out: Dict[str, Dict[str, Any]] = {}
        for rec in recs:
            if not isinstance(rec, dict) or id_field not in rec:
                raise SourceError(f"record without {id_field!r}: {rec!r}")
            key = str(rec[id_field])
            if key in out:
                raise SourceError(f"duplicate {id_field!r}: {key!r}")
            out[key] = rec
        return out

    def _text_of(self, rec: Dict[str, Any]) -> str:
        if self.text_fields:
            keys = self.text_fields
        else:
            keys = [k for k, v in rec.items() if k != self.id_field and isinstance(v, str)]
        return "\n".join(str(rec[k]) for k in keys if rec.get(k))

    @staticmethod
    def _digest(rec: Dict[str, Any]) -> str:
        return hashlib.sha1(json.dumps(rec, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()

    # ---- syncing ------------------------------------------------------
    def poll_once(self) -> ChangeSet:
        """Synchronise the index with the source; returns what changed."""
        with self._poll_lock:
            changes = ChangeSet()
            try:
                records = self._load()
            except SourceError as exc:
                self.last_error = changes.error = str(exc)
                log.warning("inventory source unreadable, keeping current index: %s", exc)
                return changes
            self.last_error = None
            for doc_id, rec in records.items():
                digest = self._digest(rec)
                old = self._hashes.get(doc_id)
                if old == digest:
                    continue
                meta = {k: v for k, v in rec.items() if k != self.id_field}
                self.engine.add_document(doc_id, self._text_of(rec), meta)
                self._hashes[doc_id] = digest
                (changes.added if old is None else changes.updated).append(doc_id)
            for doc_id in [d for d in self._hashes if d not in records]:
                self.engine.remove_document(doc_id)
                del self._hashes[doc_id]
                changes.removed.append(doc_id)
        if changes and self.on_change:
            try:
                self.on_change(changes)
            except Exception:                         # a bad callback must not kill the worker
                log.exception("on_change callback failed")
        return changes

    # ---- background thread -------------------------------------------
    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                self.poll_once()
            except Exception:
                log.exception("unexpected watcher failure")
            self._stop.wait(self.interval)

    def start(self) -> "InventoryWatcher":
        if self._thread and self._thread.is_alive():
            return self
        self._stop.clear()
        self.poll_once()                              # index is warm before start() returns
        self._thread = threading.Thread(target=self._run, name="inventory-watcher", daemon=True)
        self._thread.start()
        return self

    def stop(self, timeout: float = 5.0) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout)

    @property
    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    def __enter__(self) -> "InventoryWatcher":
        return self.start()

    def __exit__(self, *exc) -> None:
        self.stop()
