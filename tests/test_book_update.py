"""Property 4: Modification puis lecture rend les nouvelles valeurs.

**Validates: Requirements 6.2, 6.3**
"""
import tempfile
from pathlib import Path

from hypothesis import given, settings, strategies as st

from app.config import load_config
from app.data.repository import SqliteRepository
from app.services.book_service import BookService, Ok
from app.services.file_storage import FileStorage

CFG = load_config(instance_path="__no_instance__", env={})

_word = st.text(
    alphabet=st.characters(whitelist_categories=("Lu", "Ll", "Nd")),
    min_size=1, max_size=8,
)
_phrase = st.lists(_word, min_size=1, max_size=4).map(" ".join)
authors_st = st.lists(
    _phrase, min_size=1, max_size=4, unique_by=lambda s: s.casefold()
)
review_st = st.one_of(
    st.none(),
    st.text(alphabet=st.characters(blacklist_categories=("Cs",), blacklist_characters="\x00"),
            max_size=60),
)


# Feature: personal-bookshelf, Property 4: Modification puis lecture rend les nouvelles valeurs
@settings(max_examples=100, deadline=None)
@given(
    old_title=_phrase,
    old_authors=authors_st,
    old_genre=st.sampled_from(CFG["GENRES"]),
    old_status=st.sampled_from(CFG["STATUSES"]),
    new_title=_phrase,
    new_authors=authors_st,
    new_genre=st.sampled_from(CFG["GENRES"]),
    new_status=st.sampled_from(CFG["STATUSES"]),
    new_review=review_st,
)
def test_update_then_read_returns_new_values(old_title, old_authors, old_genre, old_status,
                                             new_title, new_authors, new_genre, new_status,
                                             new_review):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        repo = SqliteRepository(root / "db" / "test.db")
        try:
            repo.init_schema()
            repo.sync_genres(CFG["GENRES"])
            storage = FileStorage(root / "covers", root / "books")
            service = BookService(repo, storage, CFG)

            created = service.create_book(
                {"title": old_title, "authors": old_authors, "genre": old_genre,
                 "status": old_status, "review": None}
            )
            assert isinstance(created, Ok), created
            book_id = created.value.id

            result = service.update_book(
                book_id,
                {"title": new_title, "authors": new_authors, "genre": new_genre,
                 "status": new_status, "review": new_review},
            )
            assert isinstance(result, Ok), result

            book = service.get_book(book_id)
            assert book is not None
            assert book.title == new_title
            assert book.authors == new_authors
            assert book.genre == new_genre
            assert book.status == new_status
            assert book.review == ((new_review or "").strip() or None)

            shelves = {v.genre: v for v in service.build_home()}
            assert new_genre in shelves
            assert book_id in [b.id for b in shelves[new_genre].books]
            if old_genre != new_genre:
                old_shelf = shelves.get(old_genre)
                assert old_shelf is None or book_id not in [b.id for b in old_shelf.books]
            # the book appears in exactly one shelf
            assert sum(b.id == book_id for v in shelves.values() for b in v.books) == 1
        finally:
            repo.close()
