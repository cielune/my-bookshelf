"""SQLite data access. No Flask and no business rules in this module."""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from app.types import BookFields, BookRecord, Genre

SCHEMA_PATH = Path(__file__).with_name("schema.sql")

_BOOK_SELECT = """
SELECT b.id, b.title, g.name AS genre, b.genre_id, b.status, b.review,
       b.cover_path, b.file_path, b.file_ext
FROM books b JOIN genres g ON g.id = b.genre_id
"""


def normalize_author_key(name: str) -> str:
    """Normalized author name: collapsed whitespace, casefolded."""
    return " ".join(name.split()).casefold()


class SqliteRepository:
    def __init__(self, database_path: str | Path) -> None:
        path = str(database_path)
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        # isolation_level=None: transactions are controlled explicitly.
        self._conn = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._depth = 0

    def close(self) -> None:
        self._conn.close()

    # -- transactions -------------------------------------------------
    @contextmanager
    def transaction(self) -> Iterator[None]:
        """All-or-nothing block. Nested use joins the outer transaction."""
        if self._depth > 0:
            self._depth += 1
            try:
                yield
            finally:
                self._depth -= 1
            return
        self._conn.execute("BEGIN")
        self._depth = 1
        try:
            yield
        except BaseException:
            self._conn.execute("ROLLBACK")
            raise
        else:
            try:
                self._conn.execute("COMMIT")
            except BaseException:
                self._conn.execute("ROLLBACK")
                raise
        finally:
            self._depth = 0

    # -- schema and genres --------------------------------------------
    def init_schema(self) -> None:
        self._conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
        self._conn.execute("PRAGMA foreign_keys = ON")

    def sync_genres(self, names: list[str]) -> None:
        with self.transaction():
            for name in names:
                self._conn.execute(
                    "INSERT OR IGNORE INTO genres (name) VALUES (?)", (name,)
                )

    def list_genres(self) -> list[Genre]:
        rows = self._conn.execute("SELECT id, name FROM genres ORDER BY id").fetchall()
        return [Genre(id=r["id"], name=r["name"]) for r in rows]

    # -- reads --------------------------------------------------------
    def _authors_by_book(self, book_ids: list[int] | None = None) -> dict[int, list[str]]:
        sql = (
            "SELECT ba.book_id, a.name FROM book_authors ba "
            "JOIN authors a ON a.id = ba.author_id"
        )
        params: tuple = ()
        if book_ids is not None:
            sql += " WHERE ba.book_id IN (%s)" % ",".join("?" * len(book_ids))
            params = tuple(book_ids)
        sql += " ORDER BY ba.book_id, ba.position"
        result: dict[int, list[str]] = {}
        for r in self._conn.execute(sql, params).fetchall():
            result.setdefault(r["book_id"], []).append(r["name"])
        return result

    @staticmethod
    def _record(row: sqlite3.Row, authors: list[str]) -> BookRecord:
        return BookRecord(
            id=row["id"],
            title=row["title"],
            authors=authors,
            genre=row["genre"],
            genre_id=row["genre_id"],
            status=row["status"],
            review=row["review"],
            cover_path=row["cover_path"],
            file_path=row["file_path"],
            file_ext=row["file_ext"],
        )

    def list_books(self) -> list[BookRecord]:
        rows = self._conn.execute(_BOOK_SELECT + " ORDER BY b.id ASC").fetchall()
        authors = self._authors_by_book()
        return [self._record(r, authors.get(r["id"], [])) for r in rows]

    def get_book(self, book_id: int) -> BookRecord | None:
        row = self._conn.execute(_BOOK_SELECT + " WHERE b.id = ?", (book_id,)).fetchone()
        if row is None:
            return None
        return self._record(row, self._authors_by_book([book_id]).get(book_id, []))

    def find_by_dedup_key(self, key: str, exclude_id: int | None = None) -> int | None:
        if exclude_id is None:
            row = self._conn.execute(
                "SELECT id FROM books WHERE dedup_key = ?", (key,)
            ).fetchone()
        else:
            row = self._conn.execute(
                "SELECT id FROM books WHERE dedup_key = ? AND id != ?", (key, exclude_id)
            ).fetchone()
        return row["id"] if row else None

    # -- writes -------------------------------------------------------
    def _link_authors(self, book_id: int, authors: list[str]) -> None:
        seen: set[str] = set()
        position = 0
        for raw in authors:
            name = " ".join(raw.split())
            key = normalize_author_key(raw)
            if not key or key in seen:
                continue
            seen.add(key)
            self._conn.execute(
                "INSERT OR IGNORE INTO authors (name, name_key) VALUES (?, ?)",
                (name, key),
            )
            author_id = self._conn.execute(
                "SELECT id FROM authors WHERE name_key = ?", (key,)
            ).fetchone()["id"]
            self._conn.execute(
                "INSERT INTO book_authors (book_id, author_id, position) VALUES (?, ?, ?)",
                (book_id, author_id, position),
            )
            position += 1

    def _delete_orphan_authors(self) -> None:
        self._conn.execute(
            "DELETE FROM authors WHERE id NOT IN (SELECT author_id FROM book_authors)"
        )

    def insert_book(self, fields: BookFields, authors: list[str]) -> int:
        with self.transaction():
            cur = self._conn.execute(
                "INSERT INTO books (title, genre_id, status, review, cover_path, "
                "file_path, file_ext, dedup_key) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    fields.title, fields.genre_id, fields.status, fields.review,
                    fields.cover_path, fields.file_path, fields.file_ext,
                    fields.dedup_key,
                ),
            )
            book_id = int(cur.lastrowid)
            self._link_authors(book_id, authors)
        return book_id

    def update_book(self, book_id: int, fields: BookFields, authors: list[str]) -> None:
        with self.transaction():
            self._conn.execute(
                "UPDATE books SET title = ?, genre_id = ?, status = ?, review = ?, "
                "cover_path = ?, file_path = ?, file_ext = ?, dedup_key = ? WHERE id = ?",
                (
                    fields.title, fields.genre_id, fields.status, fields.review,
                    fields.cover_path, fields.file_path, fields.file_ext,
                    fields.dedup_key, book_id,
                ),
            )
            self._conn.execute("DELETE FROM book_authors WHERE book_id = ?", (book_id,))
            self._link_authors(book_id, authors)
            self._delete_orphan_authors()

    def delete_book(self, book_id: int) -> None:
        with self.transaction():
            self._conn.execute("DELETE FROM books WHERE id = ?", (book_id,))
            self._delete_orphan_authors()
