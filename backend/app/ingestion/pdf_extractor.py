import re
import threading

import pypdfium2 as pdfium
from pypdfium2.raw import FPDF_PAGEOBJ_IMAGE

_pdfium_lock = threading.Lock()  # PDFium is not thread-safe


def _clean(text: str) -> str:
    text = text.replace("\r\n", "\n")
    text = re.sub(r"[\x02\ufffe]\n?", "", text)  # PDFium's mark for a word hyphenated across lines
    return re.sub(r"[\x00-\x08\x0b-\x1f\ufffd\uffff]", "", text)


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
            for number in range(first, min(last or total, total) + 1):
                page = pdf[number - 1]
                text = _clean(page.get_textpage().get_text_range())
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
