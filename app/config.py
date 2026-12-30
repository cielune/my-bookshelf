"""Configuration par défaut. Surchargeable par instance/config.py ou variables d'environnement."""
import importlib.util
import json
import os


class Config:
    DATABASE_PATH = "instance/bookshelf.db"
    COVERS_DIR = "instance/covers"
    BOOKS_DIR = "instance/books"
    GENRES = ["Novels", "Mystery", "Psychology", "Design", "Science Fiction",
              "Fantasy", "Romance", "Biography", "History", "Self-Help", "Other"]
    # Couleur fixe et semi-transparente de Base_Étagère par genre (8.12, 8.13)
    GENRE_COLORS = {
        "Novels": "rgba(139, 94, 60, 0.55)",
        "Mystery": "rgba(128, 74, 176, 0.55)",
        "Psychology": "rgba(25, 45, 105, 0.55)",
        "Design": "rgba(47, 111, 217, 0.55)",
        "Science Fiction": "rgba(22, 90, 60, 0.55)",
        "Fantasy": "rgba(232, 120, 170, 0.55)",
        "Romance": "rgba(204, 40, 40, 0.55)",
        "Biography": "rgba(240, 138, 36, 0.55)",
        "History": "rgba(140, 200, 120, 0.55)",
        "Self-Help": "rgba(242, 194, 48, 0.55)",
        "Other": "rgba(190, 190, 190, 0.55)",
    }
    NEUTRAL_COLOR_GENRE = "Other"  # la Couleur_Neutre est la couleur de ce genre (8.14)
    COVER_FORMATS = {"jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp"}
    COVER_MAX_BYTES = 5 * 1024 * 1024
    BOOK_FORMATS = {"pdf": "application/pdf", "epub": "application/epub+zip"}
    BOOK_MAX_BYTES = 100 * 1024 * 1024
    OPENLIBRARY_MAX_RESULTS = 10
    OPENLIBRARY_MAX_COVERS = 8
    OPENLIBRARY_TIMEOUT_S = 5
    COVER_WIDTH_DESKTOP = 140
    COVER_WIDTH_MOBILE = 110
    MOBILE_BREAKPOINT = 768
    MIN_SHELF_COVERS = 3
    STATUSES = ["To read", "Reading", "Read"]


ENV_PREFIX = "BOOKSHELF_"


def _public_defaults():
    return {k: v for k, v in vars(Config).items() if k.isupper()}


def _coerce(raw, default):
    """Convertit une valeur d'environnement vers le type de la valeur par défaut."""
    if isinstance(default, bool):
        return raw.strip().lower() in ("1", "true", "yes", "on")
    if isinstance(default, int):
        return int(raw)
    if isinstance(default, float):
        return float(raw)
    if isinstance(default, (list, dict)):
        return json.loads(raw)
    return raw


def load_config(instance_path="instance", env=None):
    """Retourne un dict : défauts, puis instance/config.py, puis variables BOOKSHELF_<NOM>."""
    env = os.environ if env is None else env
    values = _public_defaults()

    path = os.path.join(instance_path, "config.py")
    if os.path.isfile(path):
        spec = importlib.util.spec_from_file_location("instance_config", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        for key in dir(module):
            if key.isupper():
                values[key] = getattr(module, key)

    for key, default in list(values.items()):
        raw = env.get(ENV_PREFIX + key)
        if raw is not None:
            values[key] = _coerce(raw, default)
    return values
