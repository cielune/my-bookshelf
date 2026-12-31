"""Property 16: Atomicité des écritures.

**Validates: Requirements 11.7**
"""
import tempfile
from pathlib import Path

from hypothesis import given, settings, strategies as st

from app.config import load_config
from app.data.repository import SqliteRepository
from app.services.book_service import BookService, Ok, Upload
from app.services.file_storage import FileStorage

CFG = load_config(instance_path="__no_instance__", env={})

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32
PDF = b"%PDF-1.4\n" + b"0" * 32


class InjectedFailure(Exception):
    pass


class Injector:
    """Counts write steps and raises at the chosen one (-1 = never)."""

    def __init__(self) -> None:
        self.fail_at = -1
        self.count = 0

    def step(self) -> None:
        current = self.count
        self.count += 1
        if current == self.fail_at:
            raise InjectedFailure(f"step {current}")


class FailingConn:
    def __init__(self, conn, injector: Injector) -> None:
        self._conn = conn
        self._inj = injector

    def execute(self, sql, *args):
        if sql.lstrip().upper().split(None, 1)[0] not in ("ROLLBACK", "SELECT"):
            self._inj.step()
        return self._conn.execute(sql, *args)

    def __getattr__(self, name):
        return getattr(self._conn, name)


class FailingStorage:
    def __init__(self, storage: FileStorage, injector: Injector) -> None:
        self._storage = storage
        self._inj = injector

    def save(self, kind, stream, ext):
        self._inj.step()
        path = self._storage.save(kind, stream, ext)
        try:
            self._inj.step()  # failure while finishing the write
        except BaseException:
            self._storage.discard(path)  # save() cleans up its own failed writes
            raise
        return path

    def __getattr__(self, name):
        return getattr(self._storage, name)


_word = st.text(
    alphabet=st.characters(whitelist_categories=("Lu", "Ll", "Nd")),
    min_size=1, max_size=8,
)
_phrase = st.lists(_word, min_size=1, max_size=3).map(" ".join)
authors_st = st.lists(_phrase, min_size=1, max_size=3, unique_by=lambda s: s.casefold())


def _snapshot(repo, root: Path):
    conn = repo._conn
    return (
        [tuple(r) for r in conn.execute("SELECT * FROM books ORDER BY id")],
        [tuple(r) for r in conn.execute("SELECT * FROM authors ORDER BY id")],
        [tuple(r) for r in conn.execute("SELECT * FROM book_authors ORDER BY book_id, position")],
        sorted(
            (str(p.relative_to(root)), p.read_bytes())
            for p in root.rglob("*") if p.is_file() and p.parent.name in ("covers", "books")
        ),
    )


# Feature: personal-bookshelf, Property 16: Atomicité des écritures
@settings(max_examples=100, deadline=None)
@given(
    operation=st.sampled_from(["create", "update", "delete"]),
    title=_phrase,
    authors=authors_st,
    other_title=_phrase,
    other_authors=authors_st,
    genre=st.sampled_from(CFG["GENRES"]),
    status=st.sampled_from(CFG["STATUSES"]),
    with_cover=st.booleans(),
    with_book=st.booleans(),
    fail_at=st.integers(min_value=0, max_value=40),
)
def test_failed_write_leaves_data_unchanged(operation, title, authors, other_title,
                                            other_authors, genre, status, with_cover,
                                            with_book, fail_at):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        repo = SqliteRepository(root / "db" / "test.db")
        try:
            repo.init_schema()
            repo.sync_genres(CFG["GENRES"])
            storage = FileStorage(root / "covers", root / "books")
            injector = Injector()
            service = BookService(repo, FailingStorage(storage, injector), CFG)

            # Pre-existing data (written without injection).
            base = service.create_book(
                {"title": "Base book", "authors": ["Base Author", "Shared Author"],
                 "genre": CFG["GENRES"][0], "status": CFG["STATUSES"][0]},
                {"cover": Upload("c.png", PNG), "book_file": Upload("b.pdf", PDF)},
            )
            assert isinstance(base, Ok), base
            base_id = base.value.id

            payload = {"title": title + " X", "authors": authors + ["Shared Author"],
                       "genre": genre, "status": status}
            files = {}
            if with_cover:
                files["cover"] = Upload("n.png", PNG + b"1")
            if with_book:
                files["book_file"] = Upload("n.pdf", PDF + b"1")

            before = _snapshot(repo, root)
            repo._conn = FailingConn(repo._conn, injector)
            injector.fail_at = fail_at
            injector.count = 0

            failed = False
            try:
                if operation == "create":
                    result = service.create_book(payload, files)
                elif operation == "update":
                    result = service.update_book(base_id, payload, files)
                else:
                    result = service.delete_book(base_id)
            except InjectedFailure:
                failed = True
            finally:
                injector.fail_at = -1
                repo._conn = repo._conn._conn

            if failed:
                assert _snapshot(repo, root) == before
                assert repo._depth == 0
            else:
                assert isinstance(result, Ok), result
        finally:
            repo.close()
