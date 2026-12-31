from hypothesis import given, settings, strategies as st

from app.services.colors import NEUTRAL_FALLBACK, resolve_genre_color

genres = st.text(max_size=8)
colors = st.text(min_size=1, max_size=20)
configs = st.dictionaries(genres, colors, max_size=10)


# Feature: personal-bookshelf, Property 11: Résolution déterministe des couleurs de genre
# **Validates: Requirements 8.12, 8.13, 8.14, 8.15**
@settings(max_examples=100)
@given(
    genre=st.one_of(st.none(), genres),
    configured=configs,
    neutral=st.one_of(st.just("Other"), genres),
)
def test_property_11_genre_color_resolution(genre, configured, neutral):
    result = resolve_genre_color(genre, configured, neutral)

    if genre is not None and genre in configured:
        assert result == configured[genre]
    elif neutral in configured:
        assert result == configured[neutral]
    else:
        assert result == NEUTRAL_FALLBACK

    # Deterministic: repeated calls give the same output
    assert resolve_genre_color(genre, configured, neutral) == result
    assert resolve_genre_color(genre, dict(configured), neutral) == result


def test_default_neutral_genre_is_other():
    assert resolve_genre_color("Unknown", {"Other": "red"}) == "red"
    assert resolve_genre_color(None, {}) == NEUTRAL_FALLBACK
