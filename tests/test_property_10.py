from hypothesis import given, settings, strategies as st

from app.services.shelf_builder import build_shelves
from app.types import BookRecord

GENRES = ["Roman", "SF", "Policier", "Histoire", "Autre"]


@st.composite
def book_lists(draw):
    ids = draw(st.lists(st.integers(min_value=1, max_value=10_000),
                        unique=True, max_size=30))
    books = []
    for i in ids:
        g = draw(st.sampled_from(GENRES))
        books.append(BookRecord(
            id=i, title=f"t{i}", authors=[], genre=g,
            genre_id=GENRES.index(g) + 1, status="to_read", review=None,
            cover_path=None, file_path=None, file_ext=None))
    return draw(st.permutations(books))


# Feature: personal-bookshelf, Property 10: Construction des étagères
@settings(max_examples=100)
@given(books=book_lists())
def test_property_10_shelf_construction(books):
    """**Validates: Requirements 7.6, 8.2, 8.3, 8.4, 8.17, 8.18**"""
    shelves = build_shelves(list(books))

    # one shelf per genre present, no empty shelf
    assert [s.genre for s in shelves].__len__() == len({s.genre for s in shelves})
    assert {s.genre for s in shelves} == {b.genre for b in books}
    assert all(s.books for s in shelves)

    # books within shelf: increasing id, right genre
    for s in shelves:
        ids = [b.id for b in s.books]
        assert ids == sorted(ids)
        assert all(b.genre == s.genre for b in s.books)

    # shelves ordered by id of first book
    firsts = [s.books[0].id for s in shelves]
    assert firsts == sorted(firsts)

    # every book exactly once
    out = [b.id for s in shelves for b in s.books]
    assert sorted(out) == sorted(b.id for b in books)
    assert sum(len(s.books) for s in shelves) == len(books)
