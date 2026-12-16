# Localized Semantic Search Engine for Monolingual Datasets

Search short business records written in Armenian, Russian or English. It matches inflected
forms and dictionary synonyms, ranks with BM25 and re-indexes when the data changes.
The core has no third-party runtime dependencies. "Semantic" means a hand-built concept dictionary,
not machine-learned embeddings.

## Install

Requires Python 3.9 or newer.

```bash
git clone https://github.com/Gegham06/Localized-Semantic-Search-Engine-for-Monolingual-Datasets.git
cd Localized-Semantic-Search-Engine-for-Monolingual-Datasets
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

## Web interface (optional, Python 3.10+)

```bash
pip install -e ".[web,fuzzy]"
streamlit run app.py
```

Type a query, choose the options in the sidebar, or upload your own `.json`, `.jsonl`
or `.csv` file. It starts with the example data.

## Typo tolerance (optional)

```bash
pip install -e ".[fuzzy]"
lssearch search examples/inventory.json "repiar" --fuzzy
```

Off by default. It applies only to words of four or more letters that match nothing.

## Command line

```bash
lssearch search examples/inventory.json "մեքենա"
lssearch search examples/inventory.json "car repair" --all
lssearch search examples/inventory.json "repair" --json
lssearch expand "car" --cross-lingual
lssearch watch examples/inventory.json
```

| Query | Meaning |
|---|---|
| `car repair` | either word (both with `--all`) |
| `"car repair"` | the words as a phrase |
| `-car` | exclude the word and its synonyms (`--no-expand`: the word only) |
| `-"car repair"` | exclude only that phrase |

A query that starts with `-` needs `--` before it. Exit codes of `search`: 0 results found,
1 no results, 2 unreadable source (or invalid arguments).

## Python

```python
from localized_search import SearchEngine

engine = SearchEngine()
engine.add_document("1", "Car repair and tyre replacement")
for hit in engine.search("tire"):
    print(hit.doc_id, hit.score, hit.text)
```

## Data sources

A `.json` list (or `{"items": [...]}`), `.jsonl`, `.csv` with a header, or a folder of `.txt`
files. Records need a unique `id`; a source with duplicate IDs is rejected and the previous
index is kept. All string fields are searched.

## Vocabulary

Edit `src/localized_search/data/concepts.json` (synonyms) and `irregular.json` (irregular
word forms). Terms must be single words.

## Tests

```bash
pytest -q
```

## Limitations

The index is held in memory and is not saved. Stemming uses light suffix rules, so some
word forms are missed or over-reduced.

## License

MIT
