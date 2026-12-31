"""Open Library client and response normalisation."""
from __future__ import annotations

import re

import requests

from app.config import Config
from app.types import CoverOption, SearchResult

BASE_URL = "https://openlibrary.org"
COVER_URL_TEMPLATE = "https://covers.openlibrary.org/b/id/{id}-L.jpg"
_COVER_URL_RE = re.compile(r"^https://covers\.openlibrary\.org/b/id/\d+-L\.jpg$")
_WORK_KEY_RE = re.compile(r"^(?:/works/)?(OL\d+W)$")


class OpenLibraryError(Exception):
    """Any failure talking to Open Library."""


def _valid_id(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def cover_url(cover_id: int) -> str:
    return COVER_URL_TEMPLATE.format(id=int(cover_id))


def parse_search(payload: dict, limit: int) -> list[SearchResult]:
    docs = payload.get("docs") if isinstance(payload, dict) else None
    results: list[SearchResult] = []
    if not isinstance(docs, list):
        return results
    for doc in docs:
        if len(results) >= limit:
            break
        if not isinstance(doc, dict):
            continue
        title = doc.get("title")
        if not isinstance(title, str) or not title.strip():
            continue
        authors = doc.get("author_name")
        if not isinstance(authors, list):
            authors = []
        authors = [a for a in authors if isinstance(a, str) and a.strip()]
        key = doc.get("key")
        cover_id = doc.get("cover_i")
        results.append(SearchResult(
            title=title,
            authors=authors,
            work_key=key if isinstance(key, str) else "",
            cover_id=cover_id if _valid_id(cover_id) else None,
        ))
    return results


def parse_covers(editions_payload: dict, limit: int) -> list[CoverOption]:
    entries = editions_payload.get("entries") if isinstance(editions_payload, dict) else None
    options: list[CoverOption] = []
    if not isinstance(entries, list):
        return options
    seen: set[int] = set()
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        covers = entry.get("covers")
        if not isinstance(covers, list):
            continue
        for cid in covers:
            if len(options) >= limit:
                return options
            if _valid_id(cid) and cid not in seen:
                seen.add(cid)
                options.append(CoverOption(cover_id=cid, url=cover_url(cid)))
    return options


class OpenLibraryClient:
    def __init__(self, timeout: float = Config.OPENLIBRARY_TIMEOUT_S,
                 max_results: int = Config.OPENLIBRARY_MAX_RESULTS,
                 max_covers: int = Config.OPENLIBRARY_MAX_COVERS,
                 session=None):
        self.timeout = timeout
        self.max_results = max_results
        self.max_covers = max_covers
        self._session = session or requests

    def _get(self, url: str, **kwargs):
        try:
            resp = self._session.get(url, timeout=self.timeout, **kwargs)
        except requests.RequestException as exc:
            raise OpenLibraryError(str(exc)) from exc
        if not 200 <= resp.status_code < 300:
            raise OpenLibraryError(f"HTTP {resp.status_code}")
        return resp

    def _get_json(self, url: str, **kwargs):
        resp = self._get(url, **kwargs)
        try:
            return resp.json()
        except ValueError as exc:
            raise OpenLibraryError("Invalid JSON") from exc

    def search(self, query: str) -> list[SearchResult]:
        params = {
            "q": query,
            "limit": self.max_results,
            "fields": "key,title,author_name,cover_i",
        }
        payload = self._get_json(f"{BASE_URL}/search.json", params=params)
        return parse_search(payload, self.max_results)

    def covers(self, work_key: str) -> list[CoverOption]:
        match = _WORK_KEY_RE.match(work_key or "")
        if not match:
            raise OpenLibraryError("Invalid work key")
        url = f"{BASE_URL}/works/{match.group(1)}/editions.json"
        payload = self._get_json(url, params={"limit": 50})
        return parse_covers(payload, self.max_covers)

    def download_cover(self, url: str) -> bytes:
        if not isinstance(url, str) or not _COVER_URL_RE.match(url):
            raise OpenLibraryError("Unsupported cover URL")
        return self._get(url).content
