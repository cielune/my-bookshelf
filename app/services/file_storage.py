"""Disk storage for covers and book files. No Flask in this module."""
from __future__ import annotations

import re
import uuid
from pathlib import Path
from typing import BinaryIO

_EXT_RE = re.compile(r"^[a-z0-9]{1,10}$")
_CHUNK = 64 * 1024


class FileMissing(Exception):
    """The requested file does not exist (or is outside the storage area)."""


class FileStorage:
    """Stores files under COVERS_DIR / BOOKS_DIR with generated uuid4 names.

    Returned paths look like ``covers/<uuid>.<ext>`` or ``books/<uuid>.<ext>``.
    """

    KINDS = ("cover", "book")
    _PREFIX = {"cover": "covers", "book": "books"}

    def __init__(self, covers_dir: str | Path, books_dir: str | Path) -> None:
        self._dirs = {
            "cover": Path(covers_dir).resolve(),
            "book": Path(books_dir).resolve(),
        }

    @classmethod
    def from_config(cls, config) -> "FileStorage":
        return cls(config["COVERS_DIR"], config["BOOKS_DIR"])

    def save(self, kind: str, stream: BinaryIO, ext: str) -> str:
        """Write the stream to a new uuid4-named file; return its relative path."""
        if kind not in self._dirs:
            raise ValueError(f"unknown kind: {kind!r}")
        ext = ext.lower().lstrip(".")
        if not _EXT_RE.match(ext):
            raise ValueError("invalid extension")
        directory = self._dirs[kind]
        directory.mkdir(parents=True, exist_ok=True)
        while True:
            name = f"{uuid.uuid4()}.{ext}"
            target = directory / name
            try:
                # "xb" never overwrites an existing file.
                handle = open(target, "xb")
            except FileExistsError:
                continue
            break
        try:
            with handle:
                while chunk := stream.read(_CHUNK):
                    handle.write(chunk)
        except BaseException:
            target.unlink(missing_ok=True)
            raise
        return f"{self._PREFIX[kind]}/{name}"

    def discard(self, relative_path: str) -> None:
        """Delete a file just written by the caller (rollback). Never raises."""
        try:
            self._resolve(relative_path).unlink(missing_ok=True)
        except (FileMissing, OSError):
            pass

    def open(self, relative_path: str) -> BinaryIO:
        """Return a binary stream for a stored file, or raise FileMissing."""
        path = self._resolve(relative_path)
        try:
            return open(path, "rb")
        except (FileNotFoundError, IsADirectoryError, NotADirectoryError):
            raise FileMissing(relative_path) from None

    def _resolve(self, relative_path: str) -> Path:
        if not isinstance(relative_path, str) or not relative_path or "\0" in relative_path:
            raise FileMissing(str(relative_path))
        normalized = relative_path.replace("\\", "/")
        parts = normalized.split("/")
        if len(parts) != 2 or parts[0] not in self._PREFIX.values() or parts[1] in ("", ".", ".."):
            raise FileMissing(relative_path)
        kind = "cover" if parts[0] == self._PREFIX["cover"] else "book"
        directory = self._dirs[kind]
        path = (directory / parts[1]).resolve()
        if path.parent != directory:
            raise FileMissing(relative_path)
        return path
