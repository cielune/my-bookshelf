"""Property 5: Suppression retire le livre et les auteurs orphelins, et conserve les fichiers.

**Validates: Requirements 7.2, 7.3, 7.7, 7.6**
"""
import tempfile
from pathlib import Path

from hypothesis import given, settings, strategies as st

from app.config import load_config
from app.data.repository import SqliteRepository
from app.services.book_service import BookService, Ok, Upload
from app.services.file_storage import FileStorage

CFG = load_config(instance_path="__no_instance__", env={})

JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 12
PDF = b"%PDF-1.4\n" + b"\x00" * 8

# Small author pool so that books share authors.
_author = st.sampled_from(["Ann", "Bob", "Cy", "Dee", "Eve", "Flo"])
_authors = st.lists(_author, min_size=1, max_size=3, unique=True)

_book = st.fixed_dictionaries({
    "authors": _authors,
    "genre": st.sampled_from(CFG["GENRES"]),
    "status": st.sampled_from(CFG["STATUSES"]),
    "cover": st.booleans(),
    "file": st.booleans(),
})
library_st = st.lists(_book, min_size=1, max_size=6)


def _author_names(repo) -> set[str]:
    rows = repo._conn.execute("SELECT name FROM authors").fetchall()
    return {r["name"] for r in rows}


def _link_count(repo, book_id) -> int:
    return repo._conn.execute(
        "SELECT COUNT(*) AS n FROM book_authors WHERE book_id = ?", (book_id,)
    ).fetchone()["n"]


# Feature: personal-bookshelf, Property 5: Suppression retire le livre et les auteurs orphelins, et conserve les fichiers
@settings(max_examples=100, deadline=None)
@given(library=library_st, data=st.data())
def test_delete_removes_book_and_orphans_keeps_files(library, data):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        repo = SqliteRepository(root / "db" / "test.db")
        try:
            repo.init_schema()
            repo.sync_genres(CFG["GENRES"])
            storage = FileStorage(root / "covers", root / "books")
            service = BookService(repo, storage, CFG)

            for i, spec in enumerate(library):
                files = {}
                if spec["cover"]:
                    files["cover"] = Upload("c.jpg", JPEG)
                if spec["file"]:
                    files["book_file"] = Upload("b.pdf", PDF)
                result = service.create_book(
                    {"title": f"Book {i}", "authors": spec["authors"],
                     "genre": spec["genre"], "status": spec["status"], "review": None},
                    files,
                )
                assert isinstance(result, Ok), result

            before = {b.id: b for b in repo.list_books()}
            target_id = data.draw(st.sampled_from(sorted(before)))
            target = before[target_id]

            result = service.delete_book(target_id)
            assert isinstance(result, Ok)

            # book and its associations are gone
            assert service.get_book(target_id) is None
            assert _link_count(repo, target_id) == 0
            after = {b.id: b for b in repo.list_books()}
            assert set(after) == set(before) - {target_id}

            # other books and their authors are intact
            for book_id, book in after.items():
                assert book == before[book_id]

            # authors: exactly those still used by a remaining book
            expected = {a for b in after.values() for a in b.authors}
            assert _author_names(repo) == expected

            # files kept on disk
            for rel in (target.cover_path, target.file_path):
                if rel is not None:
                    with storage.open(rel) as fh:
                        assert fh.read()

            # a genre left without books yields no shelf
            shelves = {v.genre for v in service.build_home()}
            assert shelves == {b.genre for b in after.values()}
            if all(b.genre != target.genre for b in after.values()):
                assert target.genre not in shelves
        finally:
            repo.close()
