PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS genres (
  id    INTEGER PRIMARY KEY AUTOINCREMENT,
  name  TEXT NOT NULL UNIQUE      -- no color stored in the database: it comes from the configuration (8.15)
);

CREATE TABLE IF NOT EXISTS authors (
  id   INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  name_key TEXT NOT NULL UNIQUE   -- normalized name (casefold, collapsed whitespace)
);

CREATE TABLE IF NOT EXISTS books (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,   -- ascending order = date added
  title      TEXT NOT NULL,
  genre_id   INTEGER NOT NULL REFERENCES genres(id),
  status     TEXT NOT NULL CHECK (status IN ('To read','Reading','Read')),
  review     TEXT,
  cover_path TEXT,                -- path relative to COVERS_DIR, or NULL
  file_path  TEXT,                -- path relative to BOOKS_DIR, or NULL
  file_ext   TEXT,                -- 'pdf' or 'epub', for the download content type
  dedup_key  TEXT NOT NULL UNIQUE,
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);

CREATE TABLE IF NOT EXISTS book_authors (
  book_id   INTEGER NOT NULL REFERENCES books(id) ON DELETE CASCADE,
  author_id INTEGER NOT NULL REFERENCES authors(id),
  position  INTEGER NOT NULL,     -- display order of the authors
  PRIMARY KEY (book_id, author_id)
);

CREATE INDEX IF NOT EXISTS idx_books_genre ON books(genre_id);
