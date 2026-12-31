"""Property 14: Le rendu des fiches et formulaires contient toutes les valeurs.

**Validates: Requirements 5.2, 6.1**
"""
import tempfile
from html.parser import HTMLParser
from pathlib import Path

from hypothesis import given, settings, strategies as st
from markupsafe import escape

from app import create_app
from app.config import load_config
from app.services.book_service import Ok

CFG = load_config(instance_path="__no_instance__", env={})

# HTML special characters, markup-like and template-like text, non ASCII.
SPECIAL = ["<script>alert(1)</script>", "</textarea>", "\"", "'", "<", ">", "&",
           "&amp;", "{{x}}", "é", "Œuvre", "日本語", "📚"]

_word = st.one_of(
    st.sampled_from(SPECIAL),
    st.text(alphabet=st.characters(blacklist_categories=("Cc", "Cs", "Zs", "Zl", "Zp")),
            min_size=1, max_size=8),
)
_phrase = st.lists(_word, min_size=1, max_size=4).map(" ".join)
authors_st = st.lists(_phrase, min_size=1, max_size=4, unique_by=lambda s: s.casefold())
# Control characters other than newline and tab cannot be typed in a textarea.
review_st = st.one_of(
    st.none(),
    st.sampled_from(["", "   ", "\n"]),
    st.lists(_word, min_size=1, max_size=6).flatmap(
        lambda words: st.sampled_from([" ", "\n", "\t"]).map(lambda sep: sep.join(words))
    ),
)

_VOID = {"input", "img", "br", "hr", "meta", "link"}


class _Page(HTMLParser):
    """Collects every element with its attributes and decoded text."""

    def __init__(self, html: str) -> None:
        super().__init__(convert_charrefs=True)
        self.elements: list[dict] = []
        self._open: list[dict] = []
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        element = {"tag": tag, "attrs": dict(attrs), "text": ""}
        self.elements.append(element)
        if tag not in _VOID:
            self._open.append(element)

    def handle_endtag(self, tag):
        for i in range(len(self._open) - 1, -1, -1):
            if self._open[i]["tag"] == tag:
                del self._open[i:]
                return

    def handle_data(self, data):
        for element in self._open:
            element["text"] += data

    def find(self, tag=None, cls=None, **attrs):
        return [
            e for e in self.elements
            if (tag is None or e["tag"] == tag)
            and (cls is None or cls in (e["attrs"].get("class") or "").split())
            and all(e["attrs"].get(k) == v for k, v in attrs.items())
        ]

    def one(self, tag=None, cls=None, **attrs):
        found = self.find(tag, cls, **attrs)
        assert len(found) == 1, (tag, cls, attrs, found)
        return found[0]

    def selected(self, select_name: str) -> list[str]:
        """Values of the selected options of the named <select>."""
        inside, values = False, []
        for e in self.elements:
            if e["tag"] == "select":
                inside = e["attrs"].get("name") == select_name
            elif e["tag"] != "option":
                inside = False
            elif inside and "selected" in e["attrs"]:
                values.append(e["attrs"].get("value"))
        return values


def _fragment(client, url: str) -> str:
    response = client.get(url, headers={"X-Requested-With": "fetch"})
    assert response.status_code == 200, response.status_code
    return response.get_data(as_text=True)


# Feature: personal-bookshelf, Property 14: Le rendu des fiches et formulaires contient toutes les valeurs
@settings(max_examples=100, deadline=None)
@given(
    title=_phrase,
    authors=authors_st,
    genre=st.sampled_from(CFG["GENRES"]),
    status=st.sampled_from(CFG["STATUSES"]),
    review=review_st,
)
def test_detail_and_edit_form_contain_all_values(title, authors, genre, status, review):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        app = create_app({
            "TESTING": True,
            "DATABASE_PATH": str(root / "db" / "test.db"),
            "COVERS_DIR": str(root / "covers"),
            "BOOKS_DIR": str(root / "books"),
            "GENRES": CFG["GENRES"],
            "STATUSES": CFG["STATUSES"],
        })
        ext = app.extensions["bookshelf"]
        try:
            created = ext["service"].create_book(
                {"title": title, "authors": authors, "genre": genre,
                 "status": status, "review": review}
            )
            assert isinstance(created, Ok), created
            book_id = created.value.id
            expected_review = (review or "").strip()
            client = app.test_client()

            # Fiche_Livre (5.2)
            html = _fragment(client, f"/books/{book_id}")
            for value in [title, *authors, genre, status, expected_review or "No review"]:
                assert str(escape(value)) in html
            page = _Page(html)
            assert not page.find("script")
            assert page.one("h2", "book-modal-title")["text"] == title
            assert page.one("p", "book-modal-authors")["text"] == ", ".join(authors)
            assert page.one("dd", "book-modal-genre")["text"] == genre
            assert page.one("dd", "book-modal-status")["text"] == status
            review_block = page.one("div", "book-modal-review")["text"].strip()
            assert review_block == (expected_review or "No review")

            # Prefilled edit form (6.1)
            form_html = _fragment(client, f"/books/{book_id}/edit")
            for value in [title, *authors, genre, status, expected_review]:
                assert str(escape(value)) in form_html
            form = _Page(form_html)
            assert not form.find("script")
            assert form.one("input", name="title")["attrs"]["value"] == title
            assert [e["attrs"]["value"] for e in form.find("input", name="authors")] == authors
            assert form.selected("genre") == [genre]
            assert form.selected("status") == [status]
            assert form.one("textarea", name="review")["text"] == expected_review
        finally:
            ext["repository"].close()
