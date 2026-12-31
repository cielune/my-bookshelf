"""HTTP routes. No business rules: read the request, call the service, pick a template."""
from __future__ import annotations

import hmac
import logging
import secrets

from flask import (Blueprint, Response, abort, current_app, jsonify, redirect,
                   render_template, render_template_string, request, send_file,
                   session)

from app.services.book_service import Err, Upload
from app.services.file_storage import FileMissing
from app.services.openlibrary import OpenLibraryError, cover_url

bp = Blueprint("web", __name__)
log = logging.getLogger(__name__)

MSG_FILE_MISSING = "The book file is missing on disk."
MSG_COVER_MISSING = "The cover image is missing on disk."
MSG_OL_FAILED = "Could not reach Open Library."
MSG_COVER_DOWNLOAD = "Could not download the selected cover from Open Library."
MSG_CSRF = "Invalid or missing security token. Reload the page and try again."

_PAGE = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>My bookshelf</title><link rel="stylesheet" href="/static/css/style.css">
<link rel="stylesheet" href="/static/css/mobile.css"
 media="(max-width: {{ config['MOBILE_BREAKPOINT'] - 0.02 }}px)"></head>
<body data-csrf-token="{{ csrf_token() }}"><main class="site-main">{{ body|safe }}</main>
<script src="/static/js/form.js"></script></body></html>"""


def _ext():
    return current_app.extensions["bookshelf"]


def _service():
    return _ext()["service"]


# -- CSRF -------------------------------------------------------------

def csrf_token() -> str:
    token = session.get("csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["csrf_token"] = token
    return token


@bp.app_context_processor
def _inject_csrf():
    return {"csrf_token": csrf_token}


@bp.before_request
def _check_csrf():
    if request.method != "POST":
        return None
    sent = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token") or ""
    expected = session.get("csrf_token") or ""
    if not expected or not hmac.compare_digest(sent, expected):
        abort(400, description=MSG_CSRF)
    return None


# -- helpers ----------------------------------------------------------

def _fragment(template: str, status: int = 200, **ctx):
    """Render a fragment; a plain (non-fetch) navigation gets it wrapped in a page."""
    html = render_template(template, **ctx)
    if request.headers.get("X-Requested-With") != "fetch":
        html = render_template_string(_PAGE, body=html)
    return Response(html, status=status, mimetype="text/html")


def _form_from_request() -> dict:
    return {
        "title": request.form.get("title", ""),
        "authors": request.form.getlist("authors"),
        "genre": request.form.get("genre", ""),
        "status": request.form.get("status", ""),
        "review": request.form.get("review", ""),
        "cover_id": request.form.get("cover_id", ""),
    }


def _form_from_book(book) -> dict:
    return {
        "title": book.title, "authors": list(book.authors), "genre": book.genre,
        "status": book.status, "review": book.review or "", "cover_id": "",
    }


def _read_upload(field: str):
    storage = request.files.get(field)
    if storage is None or not storage.filename:
        return None
    return Upload(filename=storage.filename, data=storage.read())


def _collect_files():
    """Uploads from the request. Returns (files, error_message_or_None)."""
    files = {}
    for field in ("cover", "book_file"):
        upload = _read_upload(field)
        if upload is not None:
            files[field] = upload
    if "cover" not in files:
        raw = (request.form.get("cover_id") or "").strip()
        if raw.isdigit() and int(raw) > 0:
            try:
                data = _ext()["openlibrary"].download_cover(cover_url(int(raw)))
            except OpenLibraryError:
                return files, MSG_COVER_DOWNLOAD
            files["cover"] = Upload(filename="cover.jpg", data=data)
    return files, None


def _render_form(book, form, errors, status):
    return _fragment("_book_form.html", status=status, form=form, errors=errors, book=book)


def _save(book):
    form = _form_from_request()
    files, problem = _collect_files()
    if problem:
        return _render_form(book, form, {"cover": problem}, 502)
    if book is None:
        result = _service().create_book(form, files)
    else:
        result = _service().update_book(book.id, form, files)
    if isinstance(result, Err):
        if set(result.errors) == {"book"}:
            abort(404)
        return _render_form(book, form, result.errors, 422)
    return redirect("/", code=303)


# -- pages ------------------------------------------------------------

@bp.get("/")
def index():
    return render_template("index.html", shelves=_service().build_home())


@bp.get("/books/new")
def new_book():
    return _render_form(None, {}, {}, 200)


@bp.post("/books")
def create_book():
    return _save(None)


def _get_or_404(book_id: int):
    book = _service().get_book(book_id)
    if book is None:
        abort(404)
    return book


@bp.get("/books/<int:book_id>")
def show_book(book_id: int):
    return _fragment("_book_modal.html", book=_get_or_404(book_id))


@bp.get("/books/<int:book_id>/edit")
def edit_book(book_id: int):
    book = _get_or_404(book_id)
    return _render_form(book, _form_from_book(book), {}, 200)


@bp.post("/books/<int:book_id>")
def update_book(book_id: int):
    if (request.form.get("_method") or "").upper() != "PUT":
        abort(405)
    return _save(_get_or_404(book_id))


@bp.post("/books/<int:book_id>/delete")
def delete_book(book_id: int):
    result = _service().delete_book(book_id)
    if isinstance(result, Err):
        abort(404)
    return redirect("/", code=303)


@bp.get("/books/<int:book_id>/file")
def book_file(book_id: int):
    book = _get_or_404(book_id)
    if not book.file_path:
        abort(404)
    try:
        stream = _ext()["storage"].open(book.file_path)
    except FileMissing:
        abort(404, description=MSG_FILE_MISSING)
    ext = book.file_ext or ""
    mime = current_app.config["BOOK_FORMATS"].get(ext, "application/octet-stream")
    return send_file(stream, mimetype=mime, as_attachment=True,
                     download_name=f"{book.title}.{ext}" if ext else book.title)


@bp.get("/books/<int:book_id>/cover")
def book_cover(book_id: int):
    book = _get_or_404(book_id)
    if not book.cover_path:
        abort(404)
    try:
        stream = _ext()["storage"].open(book.cover_path)
    except FileMissing:
        abort(404, description=MSG_COVER_MISSING)
    ext = book.cover_path.rsplit(".", 1)[-1].lower()
    mime = current_app.config["COVER_FORMATS"].get(ext, "application/octet-stream")
    return send_file(stream, mimetype=mime)


# -- Open Library JSON API ------------------------------------------------

@bp.get("/api/openlibrary/search")
def api_search():
    query = (request.args.get("q") or "").strip()
    if not query:
        return jsonify({"results": []})
    try:
        results = _ext()["openlibrary"].search(query)
    except OpenLibraryError:
        return jsonify({"error": MSG_OL_FAILED}), 502
    return jsonify({"results": [
        {"title": r.title, "authors": r.authors, "work_key": r.work_key} for r in results
    ]})


@bp.get("/api/openlibrary/covers")
def api_covers():
    work = (request.args.get("work") or "").strip()
    if not work:
        return jsonify({"covers": []})
    try:
        covers = _ext()["openlibrary"].covers(work)
    except OpenLibraryError:
        return jsonify({"error": MSG_OL_FAILED}), 502
    return jsonify({"covers": [{"cover_id": c.cover_id, "url": c.url} for c in covers]})


# -- error handlers -----------------------------------------------------

def _error(status: int, message: str):
    if request.path.startswith("/api/"):
        return jsonify({"error": message}), status
    return Response(message, status=status, mimetype="text/plain")


@bp.app_errorhandler(400)
def _bad_request(exc):
    return _error(400, getattr(exc, "description", None) or "Bad request.")


@bp.app_errorhandler(404)
def _not_found(exc):
    desc = getattr(exc, "description", "")
    known = desc in (MSG_FILE_MISSING, MSG_COVER_MISSING)
    return _error(404, desc if known else "Not found.")


@bp.app_errorhandler(405)
def _not_allowed(_exc):
    return _error(405, "Method not allowed.")


@bp.app_errorhandler(413)
def _too_large(_exc):
    return _error(413, "Upload too large.")


@bp.app_errorhandler(500)
def _server_error(exc):
    log.exception("Unhandled error", exc_info=getattr(exc, "original_exception", exc))
    return _error(500, "Something went wrong. Please try again.")
