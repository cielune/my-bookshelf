"""Property 3: Détection des doublons par Clé_Doublon.

**Validates: Requirements 1.10, 6.6, 6.7**
"""
import tempfile
from pathlib import Path

from hypothesis import given, settings, strategies as st

from app.config import load_config
from app.data.repository import SqliteRepository
from app.services.book_service import BookService, Err, Ok, Upload, MSG_DUPLICATE
from app.services.file_storage import FileStorage

CFG = load_config(instance_path="__no_instance__", env={})

_word = st.text(
    alphabet="abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789",
    min_size=1, max_size=8,
)
_phrase = st.lists(_word, min_size=1, max_size=3).map(" ".join)
authors_st = st.lists(_phrase, min_size=1, max_size=4, unique_by=lambda s: s.casefold())
cover_st = st.one_of(
    st.none(),
    st.binary(max_size=32).map(lambda b: Upload("c.png", b"\x89PNG\r\n\x1a\n" + b)),
)
_case_st = st.sampled_from([str.upper, str.lower, str.swapcase, str.title, lambda s: s])
_pad_st = st.sampled_from(["", " ", "  ", "\t"])


@st.composite
def variant_st(draw, title, authors):
    """A title/authors variant with the same Clé_Doublon."""
    def vary(text):
        words = text.split()
        sep = draw(st.sampled_from([" ", "  ", " \t "]))
        return draw(_pad_st) + draw(_case_st)(sep.join(words)) + draw(_pad_st)

    names = [vary(a) for a in authors]
    names = draw(st.permutations(names))
    return vary(title), list(names)


def _setup(root):
    repo = SqliteRepository(root / "db" / "test.db")
    repo.init_schema()
    repo.sync_genres(CFG["GENRES"])
    service = BookService(repo, FileStorage(root / "covers", root / "books"), CFG)
    return repo, service


def _data(title, authors, genre, status):
    return {"title": title, "authors": authors, "genre": genre, "status": status}


def _snapshot(service, book_id):
    b = service.get_book(book_id)
    return (b.title, tuple(b.authors), b.genre, b.status, b.review, b.cover_path)


# Feature: personal-bookshelf, Property 3: Détection des doublons par Clé_Doublon
@settings(max_examples=100, deadline=None)
@given(
    data=st.data(),
    title=_phrase,
    authors=authors_st,
    other_title=_phrase,
    other_authors=authors_st,
    genre=st.sampled_from(CFG["GENRES"]),
    status=st.sampled_from(CFG["STATUSES"]),
    cover=cover_st,
)
def test_duplicate_key_detection(data, title, authors, other_title, other_authors,
                                 genre, status, cover):
    v_title, v_authors = data.draw(variant_st(title, authors))
    with tempfile.TemporaryDirectory() as tmp:
        repo, service = _setup(Path(tmp))
        try:
            first = service.create_book(_data(title, authors, genre, status))
            assert isinstance(first, Ok), first
            first_id = first.value.id

            # 1.10: creating a variant (optionally with a different cover) is refused
            files = {"cover": cover} if cover is not None else {}
            before = len(repo.list_books())
            res = service.create_book(_data(v_title, v_authors, genre, status), files)
            assert isinstance(res, Err)
            assert MSG_DUPLICATE in res.errors.values()
            assert MSG_DUPLICATE == "Book already added"
            assert len(repo.list_books()) == before

            # 6.6: modifying another book to take that key is refused, values unchanged
            from app.services.book_service import dedup_key
            if dedup_key(other_title, other_authors) != dedup_key(title, authors):
                second = service.create_book(_data(other_title, other_authors, genre, status))
                assert isinstance(second, Ok), second
                second_id = second.value.id
                snap = _snapshot(service, second_id)
                count = len(repo.list_books())
                res = service.update_book(
                    second_id, _data(v_title, v_authors, genre, status), files
                )
                assert isinstance(res, Err)
                assert MSG_DUPLICATE in res.errors.values()
                assert _snapshot(service, second_id) == snap
                assert len(repo.list_books()) == count

            # 6.7: re-saving a book without changing its key succeeds
            res = service.update_book(first_id, _data(v_title, v_authors, genre, status))
            assert isinstance(res, Ok), res
            assert dedup_key(res.value.title, res.value.authors) == dedup_key(title, authors)
        finally:
            repo.close()
