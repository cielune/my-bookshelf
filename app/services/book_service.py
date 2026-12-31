"""Book use cases. No Flask in this module; collaborators are injected."""
from __future__ import annotations

import io
import sqlite3
from dataclasses import dataclass
from typing import Generic, TypeVar

from app.services.colors import resolve_genre_color
from app.services.file_validation import detect_format, validate_upload
from app.services.shelf_builder import build_shelves
from app.services.shelf_layout import base_width
from app.types import BookFields, BookRecord

SEP = "\u241f"

MSG_TITLE = "Title is required."
MSG_AUTHORS = "At least one author is required."
MSG_GENRE = "Please choose a genre."
MSG_STATUS = "Please choose a status."
MSG_DUPLICATE = "Book already added"
MSG_NOT_FOUND = "Book not found."

T = TypeVar("T")


@dataclass(frozen=True)
class Ok(Generic[T]):
    value: T


@dataclass(frozen=True)
class Err:
    errors: dict[str, str]


@dataclass(frozen=True)
class Upload:
    """An uploaded file already read into memory."""
    filename: str
    data: bytes


@dataclass(frozen=True)
class ShelfView:
    genre: str
    color: str
    books: list[BookRecord]
    count: int
    base_width: int


def _norm(text: str) -> str:
    return " ".join(text.split()).casefold()


def dedup_key(title: str, authors: list[str]) -> str:
    """Normalized title + sorted normalized authors, joined by U+241F."""
    names = sorted({k for k in (_norm(a) for a in authors) if k})
    return SEP.join([_norm(title), *names])


def _clean_authors(raw) -> list[str]:
    """Collapse whitespace, drop empty names and case-insensitive repeats."""
    seen: set[str] = set()
    result: list[str] = []
    for item in raw or []:
        name = " ".join(str(item or "").split())
        key = name.casefold()
        if name and key not in seen:
            seen.add(key)
            result.append(name)
    return result


class BookService:
    def __init__(self, repository, storage, config) -> None:
        self._repo = repository
        self._storage = storage
        self._cfg = config

    # -- reads --------------------------------------------------------
    def get_book(self, book_id: int) -> BookRecord | None:
        return self._repo.get_book(book_id)

    def build_home(self, cover_w: int | None = None,
                   available_w: int = 10**6) -> list[ShelfView]:
        """Shelves with their resolved color and Shelf_Base width."""
        cover_w = self._cfg["COVER_WIDTH_DESKTOP"] if cover_w is None else cover_w
        min_covers = self._cfg["MIN_SHELF_COVERS"]
        views = []
        for shelf in build_shelves(self._repo.list_books()):
            color = resolve_genre_color(
                shelf.genre, self._cfg["GENRE_COLORS"], self._cfg["NEUTRAL_COLOR_GENRE"]
            )
            views.append(ShelfView(
                genre=shelf.genre, color=color, books=shelf.books,
                count=len(shelf.books),
                base_width=base_width(len(shelf.books), cover_w, available_w, min_covers),
            ))
        return views

    # -- writes -------------------------------------------------------
    def create_book(self, data: dict, files: dict | None = None) -> Ok | Err:
        return self._save(None, data, files or {})

    def update_book(self, book_id: int, data: dict, files: dict | None = None) -> Ok | Err:
        existing = self._repo.get_book(book_id)
        if existing is None:
            return Err({"book": MSG_NOT_FOUND})
        return self._save(existing, data, files or {})

    def delete_book(self, book_id: int) -> Ok | Err:
        """Delete the row and orphan authors. Files are kept on disk."""
        if self._repo.get_book(book_id) is None:
            return Err({"book": MSG_NOT_FOUND})
        with self._repo.transaction():
            self._repo.delete_book(book_id)
        return Ok(None)

    # -- internals ----------------------------------------------------
    def _validate(self, data: dict, files: dict, exclude_id: int | None):
        errors: dict[str, str] = {}
        title = " ".join(str(data.get("title") or "").split())
        if not title:
            errors["title"] = MSG_TITLE
        authors = _clean_authors(data.get("authors"))
        if not authors:
            errors["authors"] = MSG_AUTHORS

        genre_id = next(
            (g.id for g in self._repo.list_genres() if g.name == data.get("genre")), None
        )
        if genre_id is None or data.get("genre") not in self._cfg["GENRES"]:
            errors["genre"] = MSG_GENRE
        status = data.get("status")
        if status not in self._cfg["STATUSES"]:
            errors["status"] = MSG_STATUS

        for field, kind in (("cover", "cover"), ("book_file", "book")):
            upload = files.get(field)
            if upload is None:
                continue
            message = validate_upload(
                upload.data[:16], len(upload.data), upload.filename, kind, self._cfg
            )
            if message:
                errors[field] = message

        key = dedup_key(title, authors)
        if not errors and self._repo.find_by_dedup_key(key, exclude_id) is not None:
            errors["title"] = MSG_DUPLICATE
        review = str(data.get("review") or "").strip() or None
        return errors, title, authors, genre_id, status, review, key

    def _store(self, kind: str, upload: Upload, written: list[str]) -> tuple[str, str]:
        ext = detect_format(upload.data[:16], upload.filename)
        path = self._storage.save(kind, io.BytesIO(upload.data), ext)
        written.append(path)
        return path, ext

    def _save(self, existing: BookRecord | None, data: dict, files: dict) -> Ok | Err:
        exclude_id = existing.id if existing else None
        errors, title, authors, genre_id, status, review, key = self._validate(
            data, files, exclude_id
        )
        if errors:
            return Err(errors)

        written: list[str] = []
        try:
            cover_path = existing.cover_path if existing else None
            file_path = existing.file_path if existing else None
            file_ext = existing.file_ext if existing else None
            if files.get("cover") is not None:
                cover_path, _ = self._store("cover", files["cover"], written)
            if files.get("book_file") is not None:
                file_path, file_ext = self._store("book", files["book_file"], written)

            fields = BookFields(
                title=title, genre_id=genre_id, status=status, review=review,
                cover_path=cover_path, file_path=file_path, file_ext=file_ext,
                dedup_key=key,
            )
            with self._repo.transaction():
                if existing is None:
                    book_id = self._repo.insert_book(fields, authors)
                else:
                    book_id = existing.id
                    self._repo.update_book(book_id, fields, authors)
            return Ok(self._repo.get_book(book_id))
        except sqlite3.IntegrityError as exc:
            self._discard(written)
            if "dedup_key" in str(exc):
                return Err({"title": MSG_DUPLICATE})
            raise
        except BaseException:
            self._discard(written)
            raise

    def _discard(self, paths: list[str]) -> None:
        for path in paths:
            self._storage.discard(path)
