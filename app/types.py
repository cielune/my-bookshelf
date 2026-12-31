"""Application types shared between layers."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Genre:
    id: int
    name: str


@dataclass(frozen=True)
class BookFields:
    title: str
    genre_id: int
    status: str
    review: str | None
    cover_path: str | None
    file_path: str | None
    file_ext: str | None
    dedup_key: str


@dataclass(frozen=True)
class BookRecord:
    id: int
    title: str
    authors: list[str]
    genre: str
    genre_id: int
    status: str
    review: str | None
    cover_path: str | None
    file_path: str | None
    file_ext: str | None


@dataclass(frozen=True)
class Shelf:
    genre: str
    color: str
    books: list[BookRecord]


@dataclass(frozen=True)
class SearchResult:
    title: str
    authors: list[str]
    work_key: str
    cover_id: int | None


@dataclass(frozen=True)
class CoverOption:
    cover_id: int
    url: str
