"""Pure grouping of books into shelves by genre."""
from app.types import BookRecord, Shelf


def build_shelves(books: list[BookRecord]) -> list[Shelf]:
    """One shelf per genre present; books sorted by id; shelves ordered by
    the id of their first book. Color is resolved later (empty here)."""
    groups: dict[str, list[BookRecord]] = {}
    for book in sorted(books, key=lambda b: b.id):
        groups.setdefault(book.genre, []).append(book)
    return [Shelf(genre=g, color="", books=bs) for g, bs in groups.items()]
