PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS genres (
  id    INTEGER PRIMARY KEY AUTOINCREMENT,
  name  TEXT NOT NULL UNIQUE      -- aucune couleur en base : elle vient de la configuration (8.15)
);

CREATE TABLE IF NOT EXISTS authors (
  id   INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  name_key TEXT NOT NULL UNIQUE   -- nom normalisé (casefold, espaces réduits)
);

CREATE TABLE IF NOT EXISTS books (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,   -- ordre croissant = date d'ajout
  title      TEXT NOT NULL,
  genre_id   INTEGER NOT NULL REFERENCES genres(id),
  status     TEXT NOT NULL CHECK (status IN ('To read','Reading','Read')),
  review     TEXT,
  cover_path TEXT,                -- chemin relatif sous COVERS_DIR, ou NULL
  file_path  TEXT,                -- chemin relatif sous BOOKS_DIR, ou NULL
  file_ext   TEXT,                -- 'pdf' ou 'epub', pour le type du téléchargement
  dedup_key  TEXT NOT NULL UNIQUE,
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);

CREATE TABLE IF NOT EXISTS book_authors (
  book_id   INTEGER NOT NULL REFERENCES books(id) ON DELETE CASCADE,
  author_id INTEGER NOT NULL REFERENCES authors(id),
  position  INTEGER NOT NULL,     -- ordre d'affichage des auteurs
  PRIMARY KEY (book_id, author_id)
);

CREATE INDEX IF NOT EXISTS idx_books_genre ON books(genre_id);
