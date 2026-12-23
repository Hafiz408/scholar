import re
import threading

import pypdfium2 as pdfium
from pypdfium2.raw import FPDF_PAGEOBJ_IMAGE

_pdfium_lock = threading.Lock()  # PDFium is not thread-safe

# Old TeX fonts put ligatures on control characters.
_LIGATURES = {"\x0b": "ff", "\x0c": "fi", "\r": "fl", "\x0e": "ffi", "\x0f": "ffl"}


def _clean(text: str) -> str:
    text = text.replace("\r\n", "\n")
    text = re.sub(r"[\x02\ufffe]\n?", "", text)  # PDFium's mark for a word hyphenated across lines
    # Only beside a letter: elsewhere the same codes are maths symbols and bullets.
    text = re.sub(
        r"(?<=[A-Za-z])[\x0b-\x0f]|[\x0b-\x0f](?=[A-Za-z])", lambda m: _LIGATURES[m[0]], text
    )
    return re.sub(r"[\x00-\x08\x0b-\x1f\ufffd\uffff]", "", text)


def _page_text(page) -> str:
    """The page's text, with full stops that old TeX maths fonts encode as colons put right.

    Such a "colon" is drawn as one dot, about as tall as it is wide: Heap.replace, not Heap : replace.
    """
    textpage = page.get_textpage()
    chars = list(textpage.get_text_range())
    if len(chars) == textpage.count_chars():  # otherwise positions don't line up
        for i, char in enumerate(chars):
            if char == ":":
                left, bottom, right, top = textpage.get_charbox(i)
                width, height = right - left, top - bottom
                if 0 < width < 2 * height and height < 2 * width:  # sideways colons are wide
                    chars[i] = "\x00"
    text = re.sub(r"(?<=\w) \x00 ?(?=\w)", ".", "".join(chars))
    return _clean(text.replace("\x00", "."))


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
    {"page_number": int, "text": str, "has_images": bool, "word_count": int}.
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
            texts = {
                n: _page_text(pdf[n - 1])
                for n in range(max(1, first - 1), min(end + 1, total) + 1)
            }
            numbers = {n: _last_number(t) for n, t in texts.items()}
            for number in range(first, end + 1):
                page = pdf[number - 1]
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
                        "has_images": any(page.get_objects(filter=[FPDF_PAGEOBJ_IMAGE], max_depth=3)),
                        "word_count": len(text.split()),
                    })
        finally:
            pdf.close()
    return pages, {"total_pages": total}
