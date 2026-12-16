import json

from localized_search.cli import main


def test_search_json_output(tmp_path, capsys):
    source = tmp_path / "items.json"
    source.write_text('[{"id": 1, "title": "car repair"}]', encoding="utf-8")
    assert main(["search", str(source), "repair", "--json"]) == 0
    rows = json.loads(capsys.readouterr().out)
    assert rows[0]["id"] == "1"
    assert rows[0]["metadata"] == {"title": "car repair"}
