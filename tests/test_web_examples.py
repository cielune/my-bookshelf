"""Example tests of the web layer (task 7.6).

Every test runs from its own temporary directory, so the real instance/ folder
(database, covers, books, config.py) is never read or written.

**Validates: Requirements 1.1, 1.2, 3.9, 4.5, 5.3, 5.4, 5.5, 7.1, 8.5, 8.9, 8.11,
8.20, 9.6, 11.1, 11.3, 11.4, 11.6, 12.2, 12.3**
"""
import io
import os
import re
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from app import create_app
from app.config import ENV_PREFIX, Config
from app.services.book_service import Ok, Upload
from tests.test_detail_form_rendering import _Page, _fragment

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
PDF = b"%PDF-1.4\n"
STATIC = Path(__file__).resolve().parents[1] / "app" / "web" / "static"
MB = 1024 * 1024
EMPTY_MESSAGE = "Your shelves are empty. Add your first book."


@pytest.fixture(autouse=True)
def isolated_cwd(tmp_path, monkeypatch):
    """The default paths are relative, so they resolve inside tmp_path."""
    monkeypatch.chdir(tmp_path)
    for name in list(os.environ):
        if name.startswith(ENV_PREFIX):
            monkeypatch.delenv(name)
    return tmp_path


@pytest.fixture
def make_app():
    apps = []

    def _make():
        app = create_app({"TESTING": True})
        apps.append(app)
        return app

    yield _make
    for app in apps:
        app.extensions["bookshelf"]["repository"].close()


@pytest.fixture
def app(make_app):
    return make_app()


def _add(app, title, genre="Novels", status="To read", review=None, files=None):
    result = app.extensions["bookshelf"]["service"].create_book(
        {"title": title, "authors": ["Jane Doe"], "genre": genre,
         "status": status, "review": review},
        files or {},
    )
    assert isinstance(result, Ok), result
    return result.value.id


def _home(client) -> _Page:
    response = client.get("/")
    assert response.status_code == 200
    return _Page(response.get_data(as_text=True))


def _options(html: str, select_name: str) -> list[str]:
    """Non-empty option values of the named <select>."""
    inside, values = False, []
    for element in _Page(html).elements:
        if element["tag"] == "select":
            inside = element["attrs"].get("name") == select_name
        elif element["tag"] != "option":
            inside = False
        elif inside and element["attrs"].get("value"):
            values.append(element["attrs"]["value"])
    return values


def _button_labels(page: _Page) -> list[str]:
    return [e["text"].strip() for e in page.find("button")]


# -- home page --------------------------------------------------------

def test_site_title_and_add_button(app):
    page = _home(app.test_client())
    assert page.one("title")["text"] == "My bookshelf"
    assert page.one("h1", "site-title")["text"] == "MY BOOKSHELF"
    button = page.one("button", id="add-book-button")
    assert button["text"] == "Add a book"
    assert button["attrs"]["data-url"] == "/books/new"


def test_empty_library_message_disappears_with_first_book(app):
    client = app.test_client()
    page = _home(client)
    assert page.one("p", "empty-library")["text"] == EMPTY_MESSAGE
    assert not page.find("section", "shelf")

    _add(app, "Dune")
    page = _home(client)
    assert not page.find(cls="empty-library")
    assert len(page.find("section", "shelf")) == 1


def test_every_shelf_has_two_rivets_and_both_arrows(app):
    _add(app, "Alone", genre="Mystery")  # fits in the width
    for i in range(30):                  # overflows any screen
        _add(app, f"Volume {i}", genre="Fantasy")

    page = _home(app.test_client())
    assert len(page.find("section", "shelf")) == 2
    assert len(page.find("div", "shelf-base")) == 2
    assert len(page.find("span", "rivet")) == 4
    assert len(page.find("span", "rivet-left")) == 2
    assert len(page.find("span", "rivet-right")) == 2
    assert len(page.find("button", "shelf-arrow-left", **{"aria-label": "Scroll left"})) == 2
    assert len(page.find("button", "shelf-arrow-right", **{"aria-label": "Scroll right"})) == 2


def test_status_is_not_shown_on_covers(app):
    for i, status in enumerate(Config.STATUSES):
        _add(app, f"Volume {i}", status=status)
    _add(app, "Illustrated", status="Reading",
         files={"cover": Upload(filename="c.png", data=PNG)})

    page = _home(app.test_client())
    shelf = page.one("section", "shelf")
    assert len(page.find("button", "book-cover-button")) == 4
    visible = [shelf["text"]] + [
        value for e in page.elements for key, value in e["attrs"].items()
        if key in ("alt", "title", "aria-label", "class") and value
    ]
    for status in Config.STATUSES:
        assert not any(status in value for value in visible), status


def test_book_without_cover_shows_placeholder_with_title(app):
    book_id = _add(app, "No Picture")
    client = app.test_client()
    assert _home(client).one("span", "cover-placeholder-title")["text"] == "No Picture"
    modal = _Page(_fragment(client, f"/books/{book_id}"))
    assert modal.one("span", "cover-placeholder-title")["text"] == "No Picture"


# -- book form --------------------------------------------------------

def test_new_form_is_empty_and_offers_all_fields(app):
    html = _fragment(app.test_client(), "/books/new")
    form = _Page(html)

    assert form.one("input", name="title")["attrs"]["value"] == ""
    assert [e["attrs"]["value"] for e in form.find("input", name="authors")] == [""]
    assert form.one("textarea", name="review")["text"] == ""
    assert form.one("input", name="cover_id")["attrs"]["value"] == ""
    assert form.one("input", name="cover")["attrs"]["type"] == "file"
    assert form.one("input", name="book_file")["attrs"]["type"] == "file"
    assert form.selected("genre") == []
    assert form.selected("status") == []
    assert _options(html, "genre") == Config.GENRES
    assert not form.find(cls="field-error")


def test_status_labels(app):
    html = _fragment(app.test_client(), "/books/new")
    assert _options(html, "status") == ["To read", "Reading", "Read"]
    labels = [e["text"] for e in _Page(html).find("option")]
    for status in ("To read", "Reading", "Read"):
        assert status in labels


# -- book details -----------------------------------------------------

@pytest.mark.parametrize("review", [None, "", "   \n "])
def test_detail_shows_no_review(app, review):
    book_id = _add(app, "Dune", review=review)
    modal = _Page(_fragment(app.test_client(), f"/books/{book_id}"))
    assert modal.one("p", "no-review")["text"] == "No review"


def test_detail_shows_the_review_instead_of_no_review(app):
    book_id = _add(app, "Dune", review="Loved it.")
    modal = _Page(_fragment(app.test_client(), f"/books/{book_id}"))
    assert modal.one("div", "book-modal-review")["text"].strip() == "Loved it."
    assert not modal.find(cls="no-review")


def test_detail_has_edit_delete_and_close_buttons(app):
    book_id = _add(app, "Dune")
    modal = _Page(_fragment(app.test_client(), f"/books/{book_id}"))
    assert modal.one("button", "button-edit")["text"] == "Edit"
    assert modal.one("button", "button-edit")["attrs"]["data-url"] == f"/books/{book_id}/edit"
    assert modal.one("button", "button-delete")["text"] == "Delete"
    close = modal.one("button", "button-close")
    assert close["text"] == "Close"
    assert "data-close" in close["attrs"]


def test_download_button_only_with_a_book_file(app):
    without = _add(app, "Paper only")
    with_file = _add(app, "Digital",
                     files={"book_file": Upload(filename="d.pdf", data=PDF)})
    client = app.test_client()

    assert not _Page(_fragment(client, f"/books/{without}")).find(cls="button-download")
    link = _Page(_fragment(client, f"/books/{with_file}")).one("a", "button-download")
    assert link["text"] == "Download"
    assert link["attrs"]["href"] == f"/books/{with_file}/file"


def test_delete_confirmation_names_the_book(app):
    book_id = _add(app, 'The "Big" <Sleep>')
    modal = _Page(_fragment(app.test_client(), f"/books/{book_id}"))

    box = modal.one("div", "delete-confirmation")
    assert "hidden" in box["attrs"]  # shown only after clicking Delete
    assert modal.one("p", "delete-confirmation-text")["text"] == (
        'Delete "The "Big" <Sleep>"? This cannot be undone.'
    )
    assert modal.one("form", "delete-form")["attrs"]["action"] == f"/books/{book_id}/delete"
    assert modal.one("button", "button-danger")["text"] == "Delete"
    assert "Cancel" in _button_labels(modal)


# -- startup and configuration ----------------------------------------

def test_startup_without_database_creates_the_four_tables(isolated_cwd, make_app):
    database = isolated_cwd / "instance" / "bookshelf.db"
    assert not database.exists()

    make_app()

    assert database.is_file()
    with closing(sqlite3.connect(database)) as connection:
        tables = {row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'")}
        genres = [row[0] for row in connection.execute(
            "SELECT name FROM genres ORDER BY id")]
    assert {"books", "authors", "book_authors", "genres"} <= tables
    assert genres == Config.GENRES


def _write_instance_config(root: Path, text: str) -> None:
    (root / "instance").mkdir()
    (root / "instance" / "config.py").write_text(text, encoding="utf-8")


def test_configured_genres_are_offered_in_the_form(isolated_cwd, make_app):
    _write_instance_config(isolated_cwd, 'GENRES = ["Poetry", "Comics", "Other"]\n')
    html = _fragment(make_app().test_client(), "/books/new")
    assert _options(html, "genre") == ["Poetry", "Comics", "Other"]


@pytest.mark.parametrize("config, desktop, mobile, breakpoint_", [
    ("", 140, 110, 768),
    ("COVER_WIDTH_DESKTOP = 200\nCOVER_WIDTH_MOBILE = 90\nMOBILE_BREAKPOINT = 600\n",
     200, 90, 600),
])
def test_cover_widths_are_emitted_as_css_variables(
        isolated_cwd, make_app, config, desktop, mobile, breakpoint_):
    _write_instance_config(isolated_cwd, config)
    style = _home(make_app().test_client()).one("style")["text"]
    base, media = style.split("@media", 1)

    assert f"--cover-w: {desktop}px;" in base
    assert f"--cover-w-desktop: {desktop}px;" in base
    assert f"--cover-w-mobile: {mobile}px;" in base
    assert f"(max-width: {breakpoint_ - 0.02}px)" in media
    assert f"--cover-w: {mobile}px;" in media


def test_configured_size_limits_apply_to_uploads(isolated_cwd, make_app):
    _write_instance_config(
        isolated_cwd, f"COVER_MAX_BYTES = {MB}\nBOOK_MAX_BYTES = {2 * MB}\n")
    app = make_app()
    client = app.test_client()
    token = _home(client).one("body")["attrs"]["data-csrf-token"]

    response = client.post(
        "/books",
        data={
            "csrf_token": token, "title": "Heavy", "authors": "Jane Doe",
            "genre": "Novels", "status": "Read",
            "cover": (io.BytesIO(PNG + b"\x00" * MB), "c.png"),
            "book_file": (io.BytesIO(PDF + b"\x00" * (2 * MB)), "b.pdf"),
        },
        headers={"X-Requested-With": "fetch"},
        content_type="multipart/form-data",
    )

    assert response.status_code == 422
    form = _Page(response.get_data(as_text=True))
    assert form.one("p", **{"data-field": "cover"})["text"] == (
        "Image too large. Maximum size is 1 MB.")
    assert form.one("p", **{"data-field": "book_file"})["text"] == (
        "File too large. Maximum size is 2 MB.")
    assert app.extensions["bookshelf"]["repository"].list_books() == []
    assert list((isolated_cwd / "instance" / "covers").iterdir()) == []
    assert list((isolated_cwd / "instance" / "books").iterdir()) == []


@pytest.mark.parametrize("config, width", [
    ("", "767.98"),
    ("MOBILE_BREAKPOINT = 600\n", "599.98"),
])
def test_mobile_stylesheet_uses_the_configured_breakpoint_on_both_pages(
        isolated_cwd, make_app, config, width):
    _write_instance_config(isolated_cwd, config)
    client = make_app().test_client()
    # A non-fetch request for a fragment gets the fallback page.
    fallback = client.get("/books/new").get_data(as_text=True)

    for page in (_home(client), _Page(fallback)):
        links = page.find("link", rel="stylesheet")
        assert [e["attrs"]["href"] for e in links] == [
            "/static/css/style.css", "/static/css/mobile.css"]
        assert links[1]["attrs"]["media"] == f"(max-width: {width}px)"


def test_stylesheets_hold_no_breakpoint():
    style = (STATIC / "css" / "style.css").read_text(encoding="utf-8")
    mobile = (STATIC / "css" / "mobile.css").read_text(encoding="utf-8")
    for css in (style, mobile):
        assert "@media" not in css
        assert not re.search(r"76[78]", css)
    assert not re.search(r"--cover-w\s*:", mobile)


# -- Open Library limits ----------------------------------------------

class _OpenLibraryStub:
    """Stands in for the HTTP session: 20 search results and 20 covers."""

    status_code = 200

    def get(self, url, **kwargs):
        self.url = url
        return self

    def json(self):
        if self.url.endswith("/search.json"):
            return {"docs": [{"title": f"Book {i}", "key": f"/works/OL{i}W"}
                             for i in range(1, 21)]}
        return {"entries": [{"covers": list(range(1, 21))}]}


def test_configured_open_library_limits_reach_the_api(isolated_cwd, make_app):
    _write_instance_config(
        isolated_cwd, "OPENLIBRARY_MAX_RESULTS = 15\nOPENLIBRARY_MAX_COVERS = 12\n")
    app = make_app()
    app.extensions["bookshelf"]["openlibrary"]._session = _OpenLibraryStub()
    client = app.test_client()

    results = client.get("/api/openlibrary/search?q=dune").get_json()["results"]
    covers = client.get("/api/openlibrary/covers?work=OL1W").get_json()["covers"]

    assert len(results) == 15
    assert len(covers) == 12


def test_form_script_has_no_hard_coded_limit():
    script = (STATIC / "js" / "form.js").read_text(encoding="utf-8")
    assert not re.search(r"MAX_RESULTS|MAX_COVERS|\.slice\(", script)
