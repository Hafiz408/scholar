import re
import threading

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c

_pdfium_lock = threading.Lock()  # PDFium is not thread-safe

# Old TeX fonts put ligatures on control characters.
_LIGATURES = {"\x0b": "ff", "\x0c": "fi", "\r": "fl", "\x0e": "ffi", "\x0f": "ffl"}


DOT, ARROW = "\ue000", "\ue001"  # private-use placeholders for misread symbols


def _clean(text: str) -> str:
    text = text.replace("\r\n", "\n")
    text = re.sub(r"[\x02\ufffe]\n?", "", text)  # PDFium's mark for a word hyphenated across lines
    # Only beside a letter: elsewhere the same codes are maths symbols and bullets.
    text = re.sub(
        r"(?<=[A-Za-z])[\x0b-\x0f]|[\x0b-\x0f](?=[A-Za-z])", lambda m: _LIGATURES[m[0]], text
    )
    return re.sub(r"[\x00-\x08\x0b-\x1f\ufffd\uffff]", "", text)


def _page_text(page) -> str:
    """The page's text, with symbols that old TeX maths fonts put on other codes put right.

    Those fonts store "." as ":" and an arrow as "!", so only the drawn shape tells them apart:
    a dot is about as tall as it is wide, an arrow is wider than tall. Colons and exclamation
    marks are long and thin, upright or sideways.
    """
    textpage = page.get_textpage()
    text = textpage.get_text_range()
    codes = [pdfium_c.FPDFText_GetUnicode(textpage.raw, i) for i in range(textpage.count_chars())]
    for char, drawn, low, high in ((":", DOT, 0.7, 1.5), ("!", ARROW, 1.2, 3)):
        shapes = []
        for i in (i for i, code in enumerate(codes) if code == ord(char)):
            left, bottom, right, top = textpage.get_charbox(i)
            width, height = right - left, top - bottom
            shapes.append(drawn if height > 0 and low < width / height < high else char)
        if len(shapes) == text.count(char):  # the text leaves out some characters
            text = re.sub(re.escape(char), lambda _: shapes.pop(0), text)
    text = re.sub(rf"(?<=\w) {DOT} ?(?=\w)", ".", text).replace(DOT, ".")
    # "Maps to" is drawn as a bar, stored as 7, joined to an arrow.
    text = text.replace(f" 7{ARROW}", " ↦").replace(ARROW, "→")
    return _clean(text)


def _last_number(text: str) -> int | None:
    """The page's last line, if that is only a number."""
    last = text.rstrip().rsplit("\n", 1)[-1].strip()
    return int(last) if last.isdecimal() else None


def extract_pdf(file_path: str, first: int = 1, last: int | None = None) -> tuple[list[dict], dict]:
    """Extract text from pages first..last (1-based, default all), skipping pages that have
    none (scans, blank pages). Raises ValueError if the file can't be opened.

    PDFium is used because it decodes the fonts of older lecture notes, where PyMuPDF loses
    digits and splits words.

    Returns (pages, {"total_pages": int}); each page is
    {"page_number": int, "text": str, "has_images": bool}.
    """
    pages = []
    with _pdfium_lock:
        try:
            pdf = pdfium.PdfDocument(file_path)
        except pdfium.PdfiumError as exc:
            raise ValueError("not a readable PDF") from exc
        try:
            total = len(pdf)
            end = min(last or total, total)
            # One extra page each side, to recognise printed page numbers.
            texts = {}
            for n in range(max(1, first - 1), min(end + 1, total) + 1):
                try:
                    texts[n] = _page_text(pdf[n - 1])
                except pdfium.PdfiumError:
                    texts[n] = ""  # one damaged page shouldn't cost the whole book
            numbers = {n: _last_number(t) for n, t in texts.items()}
            for number in range(first, end + 1):
                text = texts[number]
                printed = numbers[number]
                # A footer counts up with the pages; a number that doesn't is data. Citing the
                # footer would send students to the wrong page.
                if printed is not None and (
                    numbers.get(number - 1) == printed - 1 or numbers.get(number + 1) == printed + 1
                ):
                    text = text.rstrip().rpartition("\n")[0]
                if text.strip():
                    pages.append({
                        "page_number": number,
                        "text": text,
                        "has_images": any(pdf[number - 1].get_objects(filter=[pdfium_c.FPDF_PAGEOBJ_IMAGE], max_depth=3)),
                    })
        finally:
            pdf.close()
    return pages, {"total_pages": total}
