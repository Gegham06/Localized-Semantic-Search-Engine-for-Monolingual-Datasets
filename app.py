"""Web interface.  Run:  streamlit run app.py"""
import tempfile
from importlib.util import find_spec
from pathlib import Path

import streamlit as st

from localized_search import InventoryWatcher, SearchEngine

EXAMPLE = Path(__file__).parent / "examples" / "inventory.json"


@st.cache_resource(max_entries=8, show_spinner="Indexing...")
def load_engine(data: bytes, suffix: str, cross_lingual: bool):
    """Index the records; returns (engine, error message or None)."""
    engine = SearchEngine(cross_lingual=cross_lingual)
    with tempfile.TemporaryDirectory() as folder:
        source = Path(folder) / f"source{suffix}"
        source.write_bytes(data)
        watcher = InventoryWatcher(source, engine)
        watcher.poll_once()
    return engine, watcher.last_error


st.set_page_config(page_title="Localized Semantic Search")
st.title("Localized Semantic Search")
st.write("Search business records written in Armenian, Russian or English.")

with st.sidebar:
    uploaded = st.file_uploader("Your data (optional)", type=["json", "jsonl", "csv"])
    cross_lingual = st.checkbox("Search across languages")
    require_all = st.checkbox("Require all words")
    expand = st.checkbox("Include synonyms", value=True)
    has_fuzzy = find_spec("rapidfuzz") is not None
    fuzzy = st.checkbox("Tolerate typos", disabled=not has_fuzzy,
                        help=None if has_fuzzy else "Install rapidfuzz to enable this.")
    limit = st.slider("Maximum results", 1, 50, 10)

data = uploaded.getvalue() if uploaded else EXAMPLE.read_bytes()
suffix = Path(uploaded.name).suffix.lower() if uploaded else ".json"
engine, error = load_engine(data, suffix, cross_lingual)
if error:
    st.error("Could not read the data. Check the file format and that every record has a unique id.")
    st.text(error)
    st.stop()

st.caption(f"{len(engine.index)} records indexed")
query = st.text_input("Search query", placeholder='car repair, "car repair", store -online')
if query:
    hits = engine.search(query, limit, "all" if require_all else "any", expand, fuzzy)
    st.subheader(f"Results: {len(hits)}")
    for hit in hits:
        with st.container(border=True):
            st.text(hit.text)        # plain text: record content is never rendered as markup
            st.text(f"ID {hit.doc_id} | score {hit.score:.2f}")
    if not hits:
        st.info("No records matched.")
    if expand:
        with st.expander("How the query was expanded"):
            st.json(engine.expand_query(query))
