"""Command line interface: ``lssearch search|expand|watch``."""
from __future__ import annotations

import argparse
import json
import sys
import time

from .engine import SearchEngine
from .watcher import InventoryWatcher


def _engine_for(source: str, cross: bool) -> tuple:
    engine = SearchEngine(cross_lingual=cross)
    watcher = InventoryWatcher(source, engine)
    watcher.poll_once()
    return engine, watcher


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="lssearch", description="Localized semantic search (hy/ru/en)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("search", help="query an inventory file/directory")
    s.add_argument("source")
    s.add_argument("query")
    s.add_argument("--limit", type=int, default=10)
    s.add_argument("--all", action="store_true", help="require every term")
    s.add_argument("--no-expand", action="store_true", help="disable semantic expansion")
    s.add_argument("--cross-lingual", action="store_true")

    s.add_argument("--fuzzy", action="store_true", help="tolerate typos (needs rapidfuzz)")
    s.add_argument("--json", action="store_true", help="print results as JSON")

    e = sub.add_parser("expand", help="show how a query is expanded")
    e.add_argument("query")
    e.add_argument("--cross-lingual", action="store_true")

    w = sub.add_parser("watch", help="watch a source and report index updates")
    w.add_argument("source")
    w.add_argument("--interval", type=float, default=1.0)

    args = ap.parse_args(argv)

    if args.cmd == "expand":
        engine = SearchEngine(cross_lingual=args.cross_lingual)
        for word, alts in engine.expand_query(args.query).items():
            print(f"{word}:")
            for stem, weight in sorted(alts.items(), key=lambda kv: -kv[1]):
                print(f"  {stem}\t{weight:.1f}")
        return 0

    if args.cmd == "search":
        engine, watcher = _engine_for(args.source, args.cross_lingual)
        if watcher.last_error:
            print(f"error: {watcher.last_error}", file=sys.stderr)
            return 2
        try:
            hits = engine.search(args.query, args.limit, "all" if args.all else "any",
                                 not args.no_expand, args.fuzzy)
        except RuntimeError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        if args.json:
            rows = [{"id": h.doc_id, "score": round(h.score, 4), "metadata": h.metadata} for h in hits]
            print(json.dumps(rows, ensure_ascii=False, indent=2))
            return 0 if hits else 1
        for h in hits:
            print(f"{h.score:6.2f}  {h.doc_id}  {h.text.splitlines()[0][:80] if h.text else ''}")
        if not hits:
            print("no results", file=sys.stderr)
        return 0 if hits else 1

    if args.cmd == "watch":
        engine = SearchEngine()
        w_ = InventoryWatcher(args.source, engine, args.interval,
                              on_change=lambda c: print(f"added={c.added} updated={c.updated} removed={c.removed}", flush=True))
        with w_:
            print(f"watching {args.source} ({len(engine.index)} docs) - Ctrl+C to stop", flush=True)
            try:
                while True:
                    time.sleep(0.5)
            except KeyboardInterrupt:
                pass
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
