"""Pure layout helpers for shelf width and horizontal scrolling."""


def base_width(n_covers: int, cover_w: int, available_w: int, min_covers: int = 3) -> int:
    """Shelf width: fits the covers (at least min_covers), capped at available_w."""
    return min(available_w, max(n_covers * cover_w, min_covers * cover_w))


def arrow_state(scroll_left: float, client_w: float, scroll_w: float) -> tuple[bool, bool]:
    """(left_active, right_active); both inactive when nothing overflows."""
    if scroll_w <= client_w:
        return (False, False)
    return (scroll_left > 0, scroll_left < scroll_w - client_w)


def next_scroll(scroll_left: float, client_w: float, scroll_w: float,
                step: float, direction: int) -> float:
    """New scroll position after one step, clamped to [0, max(0, scroll_w - client_w)]."""
    max_scroll = max(0, scroll_w - client_w)
    return min(max(scroll_left + direction * step, 0), max_scroll)
