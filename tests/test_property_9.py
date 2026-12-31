from hypothesis import given, settings, strategies as st

from app.services.openlibrary import parse_covers

cover_ids = st.one_of(
    st.integers(min_value=-5, max_value=50),
    st.none(), st.booleans(), st.text(max_size=3), st.floats(allow_nan=False),
)
entries = st.one_of(
    st.fixed_dictionaries({"covers": st.lists(cover_ids, max_size=10)}),
    st.fixed_dictionaries({}, optional={"covers": st.one_of(st.none(), st.text())}),
    st.none(), st.integers(),
)
payloads = st.one_of(
    st.fixed_dictionaries({"entries": st.lists(entries, max_size=15)}),
    st.dictionaries(st.text(max_size=3), st.none(), max_size=2),
)


def _valid_ids(payload):
    ids = set()
    for e in payload.get("entries", []) or []:
        if isinstance(e, dict) and isinstance(e.get("covers"), list):
            for c in e["covers"]:
                if isinstance(c, int) and not isinstance(c, bool) and c > 0:
                    ids.add(c)
    return ids


# Feature: personal-bookshelf, Property 9: Couvertures proposées bornées et valides
@settings(max_examples=100)
@given(payload=payloads, limit=st.integers(min_value=0, max_value=12))
def test_property_9_covers_bounded_and_valid(payload, limit):
    """**Validates: Requirements 3.1**"""
    result = parse_covers(payload, limit)
    ids = [c.cover_id for c in result]

    assert len(result) <= limit
    assert len(ids) == len(set(ids))
    assert set(ids) <= _valid_ids(payload)
    assert all(c.url == f"https://covers.openlibrary.org/b/id/{c.cover_id}-L.jpg"
               for c in result)
    # bound is tight: fills up to limit when enough distinct valid ids exist
    assert len(result) == min(limit, len(_valid_ids(payload)))
