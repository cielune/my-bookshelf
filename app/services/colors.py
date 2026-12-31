"""Genre color resolution (pure, deterministic, no DB access)."""
from typing import Mapping, Optional

NEUTRAL_FALLBACK = "rgba(190, 190, 190, 0.55)"


def resolve_genre_color(
    genre: Optional[str],
    configured: Mapping[str, str],
    neutral_genre: str = "Other",
) -> str:
    """Return the configured color of `genre`, else the neutral color.

    The neutral color is the configured color of `neutral_genre`, or
    NEUTRAL_FALLBACK if that is not configured either.
    """
    if genre is not None and genre in configured:
        return configured[genre]
    return configured.get(neutral_genre, NEUTRAL_FALLBACK)
