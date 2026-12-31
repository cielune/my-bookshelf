"""Property 15: Synchronisation des genres sans perte.

**Validates: Requirements 11.5**
"""
from hypothesis import given, settings, strategies as st

from app.data.repository import SqliteRepository
from app.types import BookFields

genre_name = st.text(
    alphabet=st.characters(blacklist_categories=("Cs",), blacklist_characters="\x00"),
    min_size=1, max_size=15,
)
genre_list = st.lists(genre_name, max_size=8)


# Feature: personal-bookshelf, Property 15: Synchronisation des genres sans perte
@settings(max_examples=100)
@given(existing=genre_list, configured=genre_list, data=st.data())
def test_sync_genres_lossless(existing, configured, data):
    repo = SqliteRepository(":memory:")
    try:
        repo.init_schema()
        repo.sync_genres(existing)
        before_genres = repo.list_genres()

        # some books attached to existing genres
        book_ids = []
        if before_genres:
            n_books = data.draw(st.integers(min_value=0, max_value=5))
            for i in range(n_books):
                g = data.draw(st.sampled_from(before_genres))
                book_ids.append(repo.insert_book(
                    BookFields(f"T{i}", g.id, "To read", None, None, None, None, f"k{i}"),
                    [f"Author {i}"],
                ))
        before_books = repo.list_books()

        repo.sync_genres(configured)
        after_genres = repo.list_genres()

        # every configured genre is present
        assert {g.name for g in after_genres} >= set(configured)
        # existing genres are preserved with the same ids and names
        assert all(g in after_genres for g in before_genres)
        # genres and books are not modified or deleted
        assert repo.list_books() == before_books
        assert [b.id for b in repo.list_books()] == book_ids

        # idempotent
        repo.sync_genres(configured)
        assert repo.list_genres() == after_genres
        assert repo.list_books() == before_books
    finally:
        repo.close()
