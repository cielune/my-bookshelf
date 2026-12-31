"""shelf_layout against the vectors shared with tests/js/shelf.test.js.

**Validates: Requirements 9.7, 9.8, 9.9, 9.10, 9.11**
"""
import json
from pathlib import Path

import pytest

from app.services.shelf_layout import arrow_state, next_scroll

VECTORS = json.loads(
    Path(__file__).with_name("shelf_vectors.json").read_text(encoding="utf-8")
)


@pytest.mark.parametrize("v", VECTORS["arrow_state"], ids=lambda v: v["name"])
def test_arrow_state_vectors(v):
    result = arrow_state(v["scroll_left"], v["client_w"], v["scroll_w"])
    assert list(result) == v["expected"]


@pytest.mark.parametrize("v", VECTORS["next_scroll"], ids=lambda v: v["name"])
def test_next_scroll_vectors(v):
    result = next_scroll(v["scroll_left"], v["client_w"], v["scroll_w"],
                         v["step"], v["direction"])
    assert result == v["expected"]
