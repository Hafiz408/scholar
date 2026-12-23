import pymupdf


def extract_pdf(file_path: str, first: int = 1, last: int | None = None) -> tuple[list[dict], dict]:
    """Extract text from pages first..last (1-based, default all), skipping pages that have none (scans, blank pages).

    Returns (pages, {"total_pages": int}); each page is
    {"page_number": int, "text": str, "has_images": bool, "word_count": int}.
    """
    pages = []
    with pymupdf.open(file_path, filetype="pdf") as pdf:
        if not pdf.is_pdf:  # PyMuPDF also opens HTML and images
            raise ValueError("not a readable PDF")
        for number in range(first, min(last or len(pdf), len(pdf)) + 1):
            page = pdf[number - 1]
            text = page.get_text(sort=True).replace("\x00", "")
            if text.strip():
                pages.append({
                    "page_number": number,
                    "text": text,
                    "has_images": bool(page.get_images()),
                    "word_count": len(text.split()),
                })
        return pages, {"total_pages": len(pdf)}
