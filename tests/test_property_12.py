"""Property 12: Largeur de la base d'étagère.

**Validates: Requirements 9.1, 9.2, 9.3**
"""
from hypothesis import given, settings, strategies as st

from app.services.shelf_layout import base_width


# Feature: personal-bookshelf, Property 12: Largeur de la base d'étagère
@settings(max_examples=100)
@given(
    n=st.integers(min_value=0, max_value=500),
    w=st.integers(min_value=1, max_value=1000),
    avail=st.integers(min_value=1, max_value=600000),
)
def test_base_width(n, w, avail):
    result = base_width(n, w, avail)
    assert result <= avail
    assert result >= min(3 * w, avail)
    if n * w <= avail:
        assert result == min(avail, max(n * w, 3 * w))
        assert result >= n * w
