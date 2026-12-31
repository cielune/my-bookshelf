"""Property 7: Stockage en chemin seul et aller-retour de téléchargement.

The download route does not exist yet, so the round trip goes through
BookService / FileStorage directly.

**Validates: Requirements 3.4, 4.2, 4.6, 6.4, 11.2**
"""
import tempfile
from pathlib import Path

from hypothesis import given, settings, strategies as st

from app.config import load_config
from app.data.repository import SqliteRepository
from app.services.book_service import BookService, Ok, Upload
from app.services.file_storage import FileStorage

CFG = load_config(instance_path="__no_instance__", env={})

_body = st.binary(max_size=200)
_COVER_MAGIC = {
    "jpeg": (b"\xff\xd8\xff\xe0", "c.jpg"),
    "png": (b"\x89PNG\r\n\x1a\n", "c.png"),
    "webp": (b"RIFF\x00\x00\x00\x00WEBP", "c.webp"),
}
_BOOK_MAGIC = {
    "pdf": (b"%PDF-1.4", "b.pdf"),
    "epub": (b"PK\x03\x04", "b.epub"),
}


def _upload(magics):
    return st.tuples(st.sampled_from(sorted(magics)), _body).map(
        lambda t: (t[0], Upload(magics[t[0]][1], magics[t[0]][0] + t[1]))
    )


cover_st = _upload(_COVER_MAGIC)
book_st = _upload(_BOOK_MAGIC)

_word = st.text(alphabet=st.characters(whitelist_categories=("Lu", "Ll", "Nd")),
                min_size=1, max_size=8)


def _read(storage, path):
    with storage.open(path) as fh:
        return fh.read()


# Feature: personal-bookshelf, Property 7: Stockage en chemin seul et aller-retour de téléchargement
@settings(max_examples=100, deadline=None)
@given(
    title=_word,
    author=_word,
    cover=cover_st,
    book=book_st,
    new_cover=cover_st,
    new_book=book_st,
)
def test_storage_path_only_and_download_round_trip(title, author, cover, book,
                                                   new_cover, new_book):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        repo = SqliteRepository(root / "db" / "test.db")
        try:
            repo.init_schema()
            repo.sync_genres(CFG["GENRES"])
            storage = FileStorage(root / "covers", root / "books")
            service = BookService(repo, storage, CFG)
            data = {"title": title, "authors": [author], "genre": CFG["GENRES"][0],
                    "status": CFG["STATUSES"][0], "review": None}

            created = service.create_book(
                data, {"cover": cover[1], "book_file": book[1]}
            )
            assert isinstance(created, Ok), created
            stored = service.get_book(created.value.id)

            # Only relative paths are stored, never absolute ones or bytes.
            assert stored.cover_path.startswith("covers/")
            assert stored.file_path.startswith("books/")
            for p in (stored.cover_path, stored.file_path):
                assert not Path(p).is_absolute() and ".." not in p

            # Files exist on disk with identical bytes; download keeps the format.
            assert _read(storage, stored.cover_path) == cover[1].data
            assert _read(storage, stored.file_path) == book[1].data
            assert stored.file_ext == book[0]
            assert stored.file_path.endswith("." + book[0])

            old_cover, old_file = stored.cover_path, stored.file_path

            # Replacement stores the new paths and keeps the old files.
            result = service.update_book(
                stored.id, data, {"cover": new_cover[1], "book_file": new_book[1]}
            )
            assert isinstance(result, Ok), result
            updated = service.get_book(stored.id)
            assert updated.cover_path != old_cover
            assert updated.file_path != old_file
            assert _read(storage, updated.cover_path) == new_cover[1].data
            assert _read(storage, updated.file_path) == new_book[1].data
            assert updated.file_ext == new_book[0]
            assert _read(storage, old_cover) == cover[1].data
            assert _read(storage, old_file) == book[1].data
        finally:
            repo.close()
