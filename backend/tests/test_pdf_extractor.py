import pymupdf
import pytest

from app.ingestion.pdf_extractor import extract_pdf


def test_keeps_short_pages_and_skips_empty_ones(tmp_path):
    """Slides often hold a few words; only pages without any text are skipped."""
    path = tmp_path / "slides.pdf"
    with pymupdf.open() as pdf:
        for text in ("Osmosis moves water", "", "Diffusion"):
            pdf.new_page().insert_text((72, 72), text or " ")
        pdf.save(path)

    pages, meta = extract_pdf(str(path))
    assert [(p["page_number"], p["word_count"]) for p in pages] == [(1, 3), (3, 1)]
    assert meta == {"total_pages": 3}


def test_non_pdf_is_rejected(tmp_path):
    path = tmp_path / "fake.pdf"
    path.write_text("<html>not a pdf</html>")
    with pytest.raises(ValueError):
        extract_pdf(str(path))


def test_clean_joins_hyphenated_words_and_drops_control_characters():
    from app.ingestion.pdf_extractor import _clean

    assert _clean("photo\ufffe\r\nsynthesis in\x01 1989\r\nis") == "photosynthesis in 1989\nis"
