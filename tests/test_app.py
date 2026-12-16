from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

APP = str(Path(__file__).parents[1] / "app.py")


def _search(query):
    app = AppTest.from_file(APP, default_timeout=30).run()
    app.text_input[0].input(query).run()
    assert not app.exception
    return app


def test_app_shows_results():
    app = _search("car repair")
    assert app.subheader[0].value == "Results: 1"
    assert "Car repair" in app.text[0].value


def test_app_reports_no_results():
    assert _search("zzzzzz").info[0].value == "No records matched."
