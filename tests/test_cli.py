import json

from localized_search.cli import main


def test_cli_search_and_expand(tmp_path, capsys):
    src = tmp_path / "inv.json"
    src.write_text(json.dumps([{"id": "1", "t": "Ինքնաշարժների վաճառք"}, {"id": "2", "t": "Խանութ"}], ensure_ascii=False), encoding="utf-8")
    assert main(["search", str(src), "մեքենա"]) == 0
    out = capsys.readouterr().out
    assert " 1 " in out and " 2 " not in out
    assert main(["search", str(src), "zzzz"]) == 1
    capsys.readouterr()
    assert main(["expand", "доставка"]) == 0
    assert "доставк" in capsys.readouterr().out
