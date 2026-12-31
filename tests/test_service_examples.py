"""Unit tests: Open Library client (simulated HTTP) and file storage errors.

**Validates: Requirements 2.2, 2.6, 2.7, 3.2, 3.8, 4.7**
"""
import json

import pytest
import requests

from app.services.file_storage import FileMissing, FileStorage
from app.services.openlibrary import (
    BASE_URL, OpenLibraryClient, OpenLibraryError,
)

COVER_URL = "https://covers.openlibrary.org/b/id/42-L.jpg"


class FakeResponse:
    def __init__(self, status_code=200, payload=None, content=b"", bad_json=False):
        self.status_code = status_code
        self._payload = payload
        self._bad_json = bad_json
        self.content = content

    def json(self):
        if self._bad_json:
            raise json.JSONDecodeError("bad", "", 0)
        return self._payload


class FakeSession:
    """Returns/raises queued outcomes in order and records every call."""

    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def _client(*outcomes):
    session = FakeSession(*outcomes)
    return OpenLibraryClient(session=session), session


# -- Requirement 2.2: no language parameter -------------------------------
def test_search_sends_no_language_parameter():
    client, session = _client(FakeResponse(payload={"docs": []}))
    client.search("dune")
    url, kwargs = session.calls[0]
    assert url == f"{BASE_URL}/search.json"
    assert kwargs["params"]["q"] == "dune"
    assert not any("lang" in key.lower() for key in kwargs["params"])
    assert "lang" not in url.lower()


def test_covers_sends_no_language_parameter():
    client, session = _client(FakeResponse(payload={"entries": []}))
    client.covers("OL1W")
    url, kwargs = session.calls[0]
    assert not any("lang" in key.lower() for key in kwargs["params"])
    assert "lang" not in url.lower()


# -- Requirements 2.6, 2.7: failures surface as OpenLibraryError ----------
def test_search_timeout_raises_openlibrary_error():
    client, _ = _client(requests.Timeout("slow"))
    with pytest.raises(OpenLibraryError):
        client.search("dune")


def test_search_http_500_raises_openlibrary_error():
    client, _ = _client(FakeResponse(status_code=500))
    with pytest.raises(OpenLibraryError, match="500"):
        client.search("dune")


def test_search_invalid_json_raises_openlibrary_error():
    client, _ = _client(FakeResponse(bad_json=True))
    with pytest.raises(OpenLibraryError, match="JSON"):
        client.search("dune")


def test_search_empty_response_gives_empty_list():
    client, _ = _client(FakeResponse(payload={"docs": []}))
    assert client.search("nothing") == []


def test_search_non_object_payload_gives_empty_list():
    client, _ = _client(FakeResponse(payload=None))
    assert client.search("x") == []


# -- Requirements 3.2, 3.8: covers --------------------------------------
def test_covers_empty_response_gives_empty_list():
    client, _ = _client(FakeResponse(payload={"entries": []}))
    assert client.covers("/works/OL1W") == []


def test_covers_timeout_raises_openlibrary_error():
    client, _ = _client(requests.ConnectionError("down"))
    with pytest.raises(OpenLibraryError):
        client.covers("OL1W")


def test_covers_rejects_invalid_work_key_without_request():
    client, session = _client()
    with pytest.raises(OpenLibraryError):
        client.covers("../etc/passwd")
    assert session.calls == []


def test_cover_download_fails_then_succeeds():
    client, session = _client(
        requests.Timeout("slow"),
        FakeResponse(content=b"\xff\xd8\xff\xe0data"),
    )
    with pytest.raises(OpenLibraryError):
        client.download_cover(COVER_URL)
    assert client.download_cover(COVER_URL) == b"\xff\xd8\xff\xe0data"
    assert len(session.calls) == 2


def test_cover_download_rejects_foreign_url():
    client, session = _client()
    with pytest.raises(OpenLibraryError):
        client.download_cover("https://evil.example/b/id/1-L.jpg")
    assert session.calls == []


# -- Requirement 4.7: missing file and path traversal ---------------------
@pytest.fixture
def storage(tmp_path):
    return FileStorage(tmp_path / "covers", tmp_path / "books")


def test_book_file_deleted_from_disk_raises_file_missing(storage, tmp_path):
    import io
    path = storage.save("book", io.BytesIO(b"%PDF-1.4"), "pdf")
    with storage.open(path) as fh:
        assert fh.read() == b"%PDF-1.4"
    (tmp_path / path).unlink()
    with pytest.raises(FileMissing):
        storage.open(path)


@pytest.mark.parametrize("bad", [
    "books/../secret.txt",
    "../books/x.pdf",
    "books/..",
    "books\\..\\secret.txt",
    "/etc/passwd",
    "books/sub/x.pdf",
    "other/x.pdf",
    "",
])
def test_directory_traversal_is_refused(storage, tmp_path, bad):
    (tmp_path / "secret.txt").write_text("secret")
    with pytest.raises(FileMissing):
        storage.open(bad)
