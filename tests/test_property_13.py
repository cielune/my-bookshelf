"""Property 13: Défilement borné et état des flèches.

**Validates: Requirements 9.7, 9.8, 9.9, 9.10, 9.11**
"""
from hypothesis import given, settings, strategies as st

from app.services.shelf_layout import arrow_state, next_scroll

num = st.integers(min_value=0, max_value=5000).map(float)
step_st = st.integers(min_value=1, max_value=1000).map(float)


# Feature: personal-bookshelf, Property 13: Défilement borné et état des flèches
@settings(max_examples=100)
@given(scroll=num, client=num, total=num, step=step_st,
       direction=st.sampled_from([-1, 1]))
def test_next_scroll_bounded(scroll, client, total, step, direction):
    max_scroll = max(0, total - client)
    result = next_scroll(scroll, client, total, step, direction)
    assert 0 <= result <= max_scroll
    # moves by step unless clamped
    assert result == min(max(scroll + direction * step, 0), max_scroll)


# Feature: personal-bookshelf, Property 13: Défilement borné et état des flèches
@settings(max_examples=100)
@given(client=num, total=num, data=st.data())
def test_arrow_state(client, total, data):
    max_scroll = max(0, total - client)
    scroll = data.draw(st.integers(min_value=0, max_value=int(max_scroll)).map(float))
    left, right = arrow_state(scroll, client, total)
    fits = total <= client
    assert left == (not fits and scroll > 0)
    assert right == (not fits and scroll < max_scroll)
    if fits:
        assert (left, right) == (False, False)


# Feature: personal-bookshelf, Property 13: Défilement borné et état des flèches
@settings(max_examples=100)
@given(client=num, total=num, step=step_st)
def test_extremes_show_first_and_last(client, total, step):
    max_scroll = max(0, total - client)
    # repeated left scrolling reaches the start: left arrow off, position 0
    pos = max_scroll
    for _ in range(int(max_scroll // step) + 2):
        pos = next_scroll(pos, client, total, step, -1)
    assert pos == 0
    assert arrow_state(pos, client, total)[0] is False
    # repeated right scrolling reaches the end: right arrow off, position max
    pos = 0.0
    for _ in range(int(max_scroll // step) + 2):
        pos = next_scroll(pos, client, total, step, 1)
    assert pos == max_scroll
    assert arrow_state(pos, client, total)[1] is False
