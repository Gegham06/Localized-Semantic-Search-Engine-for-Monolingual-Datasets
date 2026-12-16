from localized_search import InventoryWatcher, SearchEngine
from localized_search.cli import main

DUPLICATE = '[{"id": 1, "title": "a shop"}, {"id": 1, "title": "b store"}]'


def test_duplicate_ids_are_reported(tmp_path):
    source = tmp_path / "items.json"
    source.write_text(DUPLICATE, encoding="utf-8")
    engine = SearchEngine()
    changes = InventoryWatcher(source, engine).poll_once()
    assert "duplicate" in changes.error
    assert len(engine.index) == 0


def test_duplicate_ids_keep_previous_index(tmp_path):
    source = tmp_path / "items.json"
    source.write_text('[{"id": 1, "title": "a shop"}]', encoding="utf-8")
    engine = SearchEngine()
    watcher = InventoryWatcher(source, engine)
    watcher.poll_once()
    source.write_text(DUPLICATE, encoding="utf-8")
    watcher.poll_once()
    assert [h.text for h in engine.search("shop")] == ["a shop"]


def test_cli_reports_unreadable_source(tmp_path, capsys):
    assert main(["search", str(tmp_path / "missing.json"), "shop"]) == 2
    assert "error:" in capsys.readouterr().err
