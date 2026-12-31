"""Pure validation of uploaded files (cover and book)."""
from typing import Literal


def detect_format(head: bytes, filename: str) -> str | None:
    if head[:3] == b"\xff\xd8\xff":
        return "jpeg"
    if head[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    if head[:5] == b"%PDF-":
        return "pdf"
    if head[:4] == b"PK\x03\x04" and (filename or "").lower().endswith(".epub"):
        return "epub"
    return None


def _get(cfg, key):
    return cfg[key] if isinstance(cfg, dict) else getattr(cfg, key)


def _mb(n: int) -> str:
    v = n / (1024 * 1024)
    return str(int(v)) if v == int(v) else f"{v:g}"


def validate_upload(head: bytes, size: int, filename: str,
                    kind: Literal["cover", "book"], cfg) -> str | None:
    if kind == "cover":
        formats = _get(cfg, "COVER_FORMATS")
        max_bytes = _get(cfg, "COVER_MAX_BYTES")
        bad_format = "Unsupported image format. Use JPEG, PNG or WebP."
        too_big = f"Image too large. Maximum size is {_mb(max_bytes)} MB."
    else:
        formats = _get(cfg, "BOOK_FORMATS")
        max_bytes = _get(cfg, "BOOK_MAX_BYTES")
        bad_format = "Unsupported file format. Use PDF or EPUB."
        too_big = f"File too large. Maximum size is {_mb(max_bytes)} MB."
    fmt = detect_format(head, filename)
    if fmt is None or fmt not in formats:
        return bad_format
    if size > max_bytes:
        return too_big
    return None
