from hypothesis import given, settings, strategies as st

from app.config import Config
from app.services.file_validation import detect_format, validate_upload

MAGICS = [b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n", b"RIFF\x00\x00\x00\x00WEBP",
          b"%PDF-", b"PK\x03\x04"]

heads = st.one_of(
    st.binary(max_size=32),
    st.builds(lambda m, t: m + t, st.sampled_from(MAGICS), st.binary(max_size=16)),
)
filenames = st.one_of(
    st.text(max_size=20),
    st.builds(lambda n, e: n + e, st.text(max_size=10),
              st.sampled_from([".epub", ".EPUB", ".pdf", ".jpg", ".txt"])),
)
kinds = st.sampled_from(["cover", "book"])


# Feature: personal-bookshelf, Property 6: Uploaded file validation
@settings(max_examples=100)
@given(head=heads, filename=filenames, kind=kinds, data=st.data())
def test_property_6_upload_validation(head, filename, kind, data):
    """**Validates: Requirements 3.5, 3.6, 3.7, 4.1, 4.3, 4.4**"""
    if kind == "cover":
        formats, limit = Config.COVER_FORMATS, Config.COVER_MAX_BYTES
        bad_format = "Unsupported image format. Use JPEG, PNG or WebP."
        too_big = "Image too large. Maximum size is 5 MB."
    else:
        formats, limit = Config.BOOK_FORMATS, Config.BOOK_MAX_BYTES
        bad_format = "Unsupported file format. Use PDF or EPUB."
        too_big = "File too large. Maximum size is 100 MB."
    size = data.draw(st.one_of(
        st.integers(min_value=0, max_value=2 * limit),
        st.sampled_from([0, limit - 1, limit, limit + 1])))

    result = validate_upload(head, size, filename, kind, Config)
    fmt = detect_format(head, filename)
    if fmt is None or fmt not in formats:
        assert result == bad_format
    elif size > limit:
        assert result == too_big
    else:
        assert result is None
