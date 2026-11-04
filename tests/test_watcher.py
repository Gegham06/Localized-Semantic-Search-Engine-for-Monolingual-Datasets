import json
import threading
import time

import pytest

from localized_search import InventoryWatcher, SearchEngine


def write(path, records):
    path.write_text(json.dumps(records, ensure_ascii=False), encoding="utf-8")


def wait_for(cond, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.02)
    return False


@pytest.fixture
def setup(tmp_path):
    src = tmp_path / "inventory.json"
    write(src, [{"id": "1", "title": "Оптовая доставка"}, {"id": "2", "title": "Մեքենաների վերանորոգում"}])
    eng = SearchEngine()
    return src, eng, InventoryWatcher(src, eng, interval=0.05)


def test_initial_load_then_incremental_changes(setup):
    src, eng, w = setup
    cs = w.poll_once()
    assert sorted(cs.added) == ["1", "2"] and not cs.updated and not cs.removed
    assert not w.poll_once()                                    # nothing changed -> no work

    write(src, [{"id": "1", "title": "Розничный магазин"},      # updated
                {"id": "2", "title": "Մեքենաների վերանորոգում"},  # unchanged
                {"id": "3", "title": "Furniture warehouse"}])  # added
    cs = w.poll_once()
    assert cs.updated == ["1"] and cs.added == ["3"] and not cs.removed
    assert eng.search("доставка") == []
    assert [r.doc_id for r in eng.search("магазин")] == ["1"]

    write(src, [{"id": "3", "title": "Furniture warehouse"}])
    cs = w.poll_once()
    assert sorted(cs.removed) == ["1", "2"]
    assert eng.index.doc_ids() == ["3"]


def test_unchanged_records_are_not_reindexed(setup, monkeypatch):
    src, eng, w = setup
    w.poll_once()
    calls = []
    orig = eng.add_document
    monkeypatch.setattr(eng, "add_document", lambda *a, **k: (calls.append(a[0]), orig(*a, **k))[1])
    write(src, [{"id": "1", "title": "Оптовая доставка"}, {"id": "2", "title": "новый текст"}])
    w.poll_once()
    assert calls == ["2"]


@pytest.mark.parametrize("bad", ["", "   ", "[{\"id\": \"1\", \"title\": ", "{not json", "42"])
def test_half_written_source_keeps_serving_old_index(setup, bad):
    src, eng, w = setup
    w.poll_once()
    src.write_text(bad, encoding="utf-8")
    cs = w.poll_once()
    assert cs.error and not cs
    assert w.last_error
    assert len(eng.index) == 2 and eng.search("доставка")       # still searchable
    write(src, [{"id": "1", "title": "Оптовая доставка"}, {"id": "2", "title": "x y z"}])
    assert w.poll_once().updated == ["2"] and w.last_error is None   # recovers


def test_missing_source_is_not_fatal(tmp_path):
    w = InventoryWatcher(tmp_path / "nope.json", SearchEngine())
    cs = w.poll_once()
    assert cs.error and not cs


def test_record_without_id_rejected_atomically(setup):
    src, eng, w = setup
    w.poll_once()
    write(src, [{"id": "1", "title": "новое"}, {"title": "no id"}])
    assert w.poll_once().error
    assert [r.doc_id for r in eng.search("доставка")] == ["1"]   # nothing half-applied


def test_csv_jsonl_and_directory_sources(tmp_path):
    csv_path = tmp_path / "inv.csv"
    csv_path.write_text("id,name,desc\n1,Խանութ,Հագուստ\n2,Склад,Мебель\n", encoding="utf-8")
    e1 = SearchEngine(); InventoryWatcher(csv_path, e1).poll_once()
    assert [r.doc_id for r in e1.search("կրպակ")] == ["1"]       # synonym of խանութ

    jl = tmp_path / "inv.jsonl"
    jl.write_text('{"id": "a", "t": "Car repair"}\n{"id": "b", "t": "Food delivery"}\n', encoding="utf-8")
    e2 = SearchEngine(); InventoryWatcher(jl, e2).poll_once()
    assert [r.doc_id for r in e2.search("automobile")] == ["a"]

    d = tmp_path / "docs"; d.mkdir()
    (d / "x.txt").write_text("Ремонт машин", encoding="utf-8")
    e3 = SearchEngine(); w3 = InventoryWatcher(d, e3); w3.poll_once()
    assert [r.doc_id for r in e3.search("автомобиль")] == ["x"]
    (d / "x.txt").unlink()
    assert w3.poll_once().removed == ["x"]


def test_text_fields_and_metadata(tmp_path):
    src = tmp_path / "i.json"
    write(src, [{"id": "1", "title": "Склад", "note": "секрет", "price": 10}])
    eng = SearchEngine()
    InventoryWatcher(src, eng, text_fields=["title"]).poll_once()
    assert eng.search("секрет") == []
    hit = eng.search("склад")[0]
    assert hit.metadata["price"] == 10


def test_background_thread_picks_up_changes_without_restart(setup):
    src, eng, w = setup
    seen = []
    w.on_change = seen.append
    with w:
        assert w.running and len(eng.index) == 2                 # warm before start() returns
        write(src, [{"id": "9", "title": "Склад автомобилей"}])
        assert wait_for(lambda: eng.index.doc_ids() == ["9"])
        assert [r.doc_id for r in eng.search("машина")] == ["9"]
    assert not w.running
    assert seen


def test_failing_callback_does_not_kill_worker(setup):
    src, eng, w = setup
    def boom(_): raise RuntimeError("x")
    w.on_change = boom
    with w:
        write(src, [{"id": "7", "title": "магазин"}])
        assert wait_for(lambda: "7" in eng.index)
        write(src, [{"id": "8", "title": "склад"}])
        assert wait_for(lambda: eng.index.doc_ids() == ["8"])


def test_searches_stay_available_during_continuous_updates(tmp_path):
    src = tmp_path / "inv.json"
    write(src, [{"id": str(i), "t": f"доставка товаров {i}"} for i in range(50)])
    eng = SearchEngine()
    w = InventoryWatcher(src, eng, interval=0.01)
    errors, empties, stop = [], [], threading.Event()

    def reader():
        while not stop.is_set():
            try:
                if not eng.search("доставка", limit=5):
                    empties.append(1)
            except Exception as exc:                              # pragma: no cover
                errors.append(exc)

    with w:
        threads = [threading.Thread(target=reader) for _ in range(4)]
        for t in threads: t.start()
        for n in range(15):
            write(src, [{"id": str(i), "t": f"доставка товаров {i} v{n}"} for i in range(50)])
            time.sleep(0.03)
        stop.set()
        for t in threads: t.join()
    assert not errors
    assert not empties, "index was momentarily empty during an update"
