"""Application factory."""
from __future__ import annotations

import os
import secrets
import threading
from pathlib import Path

from flask import Flask, g

from app.config import load_config
from app.data.repository import SqliteRepository
from app.services.book_service import BookService
from app.services.file_storage import FileStorage
from app.services.openlibrary import OpenLibraryClient

# Room for the text fields and the cover next to the book file in one request.
UPLOAD_MARGIN_BYTES = 1024 * 1024


def create_app(config: dict | None = None) -> Flask:
    """Build the Flask app. `config` overrides the loaded defaults."""
    cfg = load_config()
    if config:
        cfg.update(config)
    cfg.setdefault("HOST", "127.0.0.1")
    cfg.setdefault("PORT", 5000)
    cfg["SECRET_KEY"] = (
        cfg.get("SECRET_KEY") or os.environ.get("BOOKSHELF_SECRET_KEY") or secrets.token_hex(32)
    )

    web_dir = Path(__file__).parent / "web"
    app = Flask(
        __name__,
        static_folder=str(web_dir / "static"),
        template_folder=str(web_dir / "templates"),
    )
    app.config.update(cfg)
    app.config["MAX_CONTENT_LENGTH"] = (
        cfg["BOOK_MAX_BYTES"] + cfg["COVER_MAX_BYTES"] + UPLOAD_MARGIN_BYTES
    )

    # Startup: folders, schema, genres (11.3, 11.5).
    Path(cfg["DATABASE_PATH"]).parent.mkdir(parents=True, exist_ok=True)
    Path(cfg["COVERS_DIR"]).mkdir(parents=True, exist_ok=True)
    Path(cfg["BOOKS_DIR"]).mkdir(parents=True, exist_ok=True)
    repository = SqliteRepository(cfg["DATABASE_PATH"])
    repository.init_schema()
    repository.sync_genres(cfg["GENRES"])

    storage = FileStorage.from_config(cfg)
    client = OpenLibraryClient(
        timeout=cfg["OPENLIBRARY_TIMEOUT_S"],
        max_results=cfg["OPENLIBRARY_MAX_RESULTS"],
        max_covers=cfg["OPENLIBRARY_MAX_COVERS"],
    )
    service = BookService(repository, storage, cfg)
    app.extensions["bookshelf"] = {
        "repository": repository,
        "storage": storage,
        "openlibrary": client,
        "service": service,
    }

    # One SQLite connection is shared, so requests are serialized.
    lock = threading.Lock()

    @app.before_request
    def _acquire():
        lock.acquire()
        g._db_lock_held = True

    @app.teardown_request
    def _release(_exc):
        if g.pop("_db_lock_held", False):
            lock.release()

    from app.web.routes import bp

    app.register_blueprint(bp)
    return app
