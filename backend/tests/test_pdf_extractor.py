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
    assert [(p["page_number"], len(p["text"].split())) for p in pages] == [(1, 3), (3, 1)]
    assert meta == {"total_pages": 3}


def test_non_pdf_is_rejected(tmp_path):
    path = tmp_path / "fake.pdf"
    path.write_text("<html>not a pdf</html>")
    with pytest.raises(ValueError):
        extract_pdf(str(path))


def test_clean_joins_hyphenated_words_and_drops_control_characters():
    from app.ingestion.pdf_extractor import _clean

    assert _clean("photo\ufffe\r\nsynthesis in\x01 1989\r\nis") == "photosynthesis in 1989\nis"


def test_clean_restores_old_tex_ligatures_next_to_letters():
    from app.ingestion.pdf_extractor import _clean

    assert _clean("su\x0e-\r\ncient \x0cles, o\x0b, re\rect, ba\x0fe\r\n\x0f item") == (
        "suffi-\ncient files, off, reflect, baffle\n item"
    )


def test_drops_printed_page_numbers_but_keeps_numbers_that_are_data(tmp_path):
    path = tmp_path / "notes.pdf"
    with pymupdf.open() as pdf:
        for text in ("Intro\n1", "Trees\n2", "Founded in\n1989", "4", "End\n5"):
            pdf.new_page().insert_text((72, 72), text)
        pdf.save(path)

    pages, _ = extract_pdf(str(path))
    assert [(p["page_number"], p["text"].split()) for p in pages] == [
        (1, ["Intro"]), (2, ["Trees"]), (3, ["Founded", "in", "1989"]), (5, ["End"]),
    ]
    # Neighbours outside the requested range still count.
    assert extract_pdf(str(path), 2, 2)[0][0]["text"].split() == ["Trees"]


def test_symbols_of_old_tex_fonts_are_told_apart_by_shape(monkeypatch):
    """Old TeX maths fonts store "." as ":" and an arrow as "!"; real ones are long and thin."""
    from unittest.mock import MagicMock
    from app.ingestion import pdf_extractor

    # (character, width, height) for each symbol, in order
    text = "x: Heap : top a : b s1 7! n1 t ! u no!"
    shapes = iter([(1, 5), (1.2, 1.2), (5, 1), (10, 6), (10, 6), (1, 8)])
    page = MagicMock()
    textpage = page.get_textpage.return_value
    textpage.get_text_range.return_value = text
    textpage.count_chars.return_value = len(text) + 1  # one character the text leaves out
    textpage.get_charbox.side_effect = lambda i: (0, 0, *next(shapes))
    monkeypatch.setattr(
        pdf_extractor.pdfium_c, "FPDFText_GetUnicode", lambda _, i: ord(("\x02" + text)[i])
    )
    assert pdf_extractor._page_text(page) == "x: Heap.top a : b s1 ↦ n1 t → u no!"
