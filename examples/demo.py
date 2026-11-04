"""Run:  python examples/demo.py   (edit examples/inventory.json while it runs)."""
import time
from pathlib import Path

from localized_search import InventoryWatcher, SearchEngine

engine = SearchEngine()
source = Path(__file__).with_name("inventory.json")

with InventoryWatcher(source, engine, interval=0.5, on_change=lambda c: print("index updated:", c)):
    for query in ['մեքենա', 'магазин', '"оптовая доставка"', 'repair', 'склад -автомобиль']:
        print(f"\n> {query}")
        for hit in engine.search(query, limit=3):
            print(f"  {hit.score:5.2f}  #{hit.doc_id}  {hit.metadata['title']}")
    time.sleep(1)
