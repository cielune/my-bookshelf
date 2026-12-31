"""Property 2: Les entrées invalides sont refusées sans effet.

**Validates: Requirements 1.4, 1.7, 6.5**
"""
import tempfile
from pathlib import Path

from hypothesis import given, settings, strategies as st

from app.config import load_config
from app.data.repository import SqliteRepository
from app.services.book_service import BookService, Err
from app.services.file_storage import FileStorage

CFG = load_config(instance_path="__no_instance__", env={})

MESSAGES = {
    "title": "Title is required.",
    "authors": "At least one author is required.",
    "genre": "Please choose a genre.",
    "status": "Please choose a status.",
}

_word = st.text(
    alphabet=st.characters(whitelist_categories=("Lu", "Ll", "Nd")),
    min_size=1, max_size=8,
)
_phrase = st.lists(_word, min_size=1, max_size=3).map(" ".join)
_blank = st.one_of(st.none(), st.text(alphabet=" \t\n", max_size=5))

valid_title = _phrase
valid_authors = st.lists(_phrase, min_size=1, max_size=3, unique_by=lambda s: s.casefold())
valid_genre = st.sampled_from(CFG["GENRES"])
valid_status = st.sampled_from(CFG["STATUSES"])

bad_title = _blank
bad_authors = st.one_of(
    st.none(),
    st.lists(st.text(alphabet=" \t", max_size=3), max_size=3),
)
bad_genre = st.one_of(
    _blank,
    _phrase.filter(lambda g: g not in CFG["GENRES"]),
)
bad_status = st.one_of(
    _blank,
    _phrase.filter(lambda s: s not in CFG["STATUSES"]),
)


@st.composite
def form_inputs(draw):
    """Form data with at least one faulty required field; returns (data, faulty)."""
    faulty = draw(st.sets(st.sampled_from(["title", "authors", "genre", "status"]),
                          min_size=1))
    pick = lambda name, bad, good: draw(bad if name in faulty else good)
    data = {
        "title": pick("title", bad_title, valid_title),
        "authors": pick("authors", bad_authors, valid_authors),
        "genre": pick("genre", bad_genre, valid_genre),
        "status": pick("status", bad_status, valid_status),
        "review": draw(st.one_of(st.none(), st.text(max_size=20))),
    }
    return data, faulty


def _snapshot(repo):
    q = repo._conn.execute
    return (
        [tuple(r) for r in q("SELECT * FROM books ORDER BY id").fetchall()],
        [tuple(r) for r in q("SELECT * FROM authors ORDER BY id").fetchall()],
        [tuple(r) for r in q("SELECT * FROM book_authors ORDER BY book_id, position").fetchall()],
    )


# Feature: personal-bookshelf, Property 2: Les entrées invalides sont refusées sans effet
@settings(max_examples=100, deadline=None)
@given(case=form_inputs())
def test_invalid_input_rejected_without_effect(case):
    data, faulty = case
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        repo = SqliteRepository(root / "db" / "test.db")
        try:
            repo.init_schema()
            repo.sync_genres(CFG["GENRES"])
            service = BookService(repo, FileStorage(root / "covers", root / "books"), CFG)

            seed = service.create_book({
                "title": "Seed Title", "authors": ["Seed Author"],
                "genre": CFG["GENRES"][0], "status": CFG["STATUSES"][0],
            })
            seed_id = seed.value.id
            before = _snapshot(repo)

            for result in (service.create_book(data),
                           service.update_book(seed_id, data)):
                assert isinstance(result, Err), result
                assert faulty <= set(result.errors), (faulty, result.errors)
                for f in faulty:
                    assert result.errors[f] == MESSAGES[f]
                assert _snapshot(repo) == before
            stored = service.get_book(seed_id)
            assert (stored.title, stored.authors) == ("Seed Title", ["Seed Author"])
            assert stored.genre == CFG["GENRES"][0]
            assert stored.status == CFG["STATUSES"][0]
        finally:
            repo.close()
