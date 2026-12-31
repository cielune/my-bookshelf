"""Property 1: Création puis lecture conserve les données.

**Validates: Requirements 1.3, 1.5, 1.6, 1.9**
"""
import tempfile
from pathlib import Path

from hypothesis import given, settings, strategies as st

from app.config import load_config
from app.data.repository import SqliteRepository
from app.services.book_service import BookService, Ok, Upload
from app.services.file_storage import FileStorage

CFG = load_config(instance_path="__no_instance__", env={})

_word = st.text(
    alphabet=st.characters(whitelist_categories=("Lu", "Ll", "Nd")),
    min_size=1, max_size=8,
)
# Whitespace already collapsed, so the stored value equals the input.
_phrase = st.lists(_word, min_size=1, max_size=4).map(" ".join)

authors_st = st.lists(
    _phrase, min_size=1, max_size=4, unique_by=lambda s: s.casefold()
)
review_st = st.one_of(
    st.none(),
    st.text(alphabet=st.characters(blacklist_categories=("Cs",), blacklist_characters="\x00"),
            max_size=60),
)
cover_st = st.one_of(
    st.none(),
    st.binary(max_size=64).map(lambda b: Upload("c.png", b"\x89PNG\r\n\x1a\n" + b)),
)
file_st = st.one_of(
    st.none(),
    st.binary(max_size=64).map(lambda b: Upload("b.pdf", b"%PDF-" + b)),
)


# Feature: personal-bookshelf, Property 1: Création puis lecture conserve les données
@settings(max_examples=100, deadline=None)
@given(
    title=_phrase,
    authors=authors_st,
    genre=st.sampled_from(CFG["GENRES"]),
    status=st.sampled_from(CFG["STATUSES"]),
    review=review_st,
    cover=cover_st,
    book_file=file_st,
)
def test_create_then_read_preserves_data(title, authors, genre, status, review,
                                         cover, book_file):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        repo = SqliteRepository(root / "db" / "test.db")
        try:
            repo.init_schema()
            repo.sync_genres(CFG["GENRES"])
            storage = FileStorage(root / "covers", root / "books")
            service = BookService(repo, storage, CFG)

            files = {}
            if cover is not None:
                files["cover"] = cover
            if book_file is not None:
                files["book_file"] = book_file

            result = service.create_book(
                {"title": title, "authors": authors, "genre": genre,
                 "status": status, "review": review},
                files,
            )
            assert isinstance(result, Ok), result
            book_id = result.value.id

            book = service.get_book(book_id)
            assert book is not None
            assert book.title == title
            assert book.authors == authors
            assert book.genre == genre
            assert book.status == status
            expected_review = (review or "").strip() or None
            assert book.review == expected_review

            # optional files are stored and readable
            if cover is None:
                assert book.cover_path is None
            else:
                with storage.open(book.cover_path) as fh:
                    assert fh.read() == cover.data
            if book_file is None:
                assert book.file_path is None
            else:
                assert book.file_ext == "pdf"
                with storage.open(book.file_path) as fh:
                    assert fh.read() == book_file.data

            # each author exists once in the authors table and is linked to the book
            rows = repo._conn.execute(
                "SELECT a.name, ba.book_id FROM authors a "
                "JOIN book_authors ba ON ba.author_id = a.id ORDER BY ba.position"
            ).fetchall()
            assert [r["name"] for r in rows] == authors
            assert all(r["book_id"] == book_id for r in rows)
            total = repo._conn.execute("SELECT COUNT(*) AS n FROM authors").fetchone()["n"]
            assert total == len(authors)
        finally:
            repo.close()
