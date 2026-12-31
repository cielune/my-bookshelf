"""Property 8: Normalisation des résultats Open Library.

**Validates: Requirements 2.1, 2.3**
"""
from hypothesis import given, settings, strategies as st

from app.config import Config
from app.services.openlibrary import parse_search

_text = st.text(max_size=20)
_author = st.text(min_size=1, max_size=15).filter(lambda s: s.strip())

_doc = st.fixed_dictionaries(
    {},
    optional={
        "title": st.one_of(_text, st.none(), st.integers()),
        "author_name": st.one_of(st.lists(_text, max_size=4), st.none()),
        "key": st.text(max_size=12),
        "cover_i": st.one_of(st.integers(min_value=-5, max_value=10**7), st.none()),
    },
)
_payload = st.fixed_dictionaries({"docs": st.lists(_doc, max_size=40)})


# Feature: personal-bookshelf, Property 8: Normalisation des résultats Open Library
@settings(max_examples=100)
@given(payload=_payload, limit=st.one_of(st.just(Config.OPENLIBRARY_MAX_RESULTS), st.integers(1, 15)))
def test_parse_search_normalises_results(payload, limit):
    results = parse_search(payload, limit)

    assert len(results) <= limit

    expected_titles = [
        d["title"] for d in payload["docs"]
        if isinstance(d.get("title"), str) and d["title"].strip()
    ][:limit]
    assert [r.title for r in results] == expected_titles

    valid_docs = [
        d for d in payload["docs"]
        if isinstance(d.get("title"), str) and d["title"].strip()
    ][:limit]
    for r, d in zip(results, valid_docs):
        assert r.title.strip()
        assert isinstance(r.authors, list)
        assert r.authors == [a for a in (d.get("author_name") or []) if a.strip()]
