"""Acts LEX.UZ first publishes only as a PDF (often a scan with no text layer).

The text layer is used when there is one. Otherwise the first pages are rendered to JPEG so
a vision-capable AI provider can read them (Optimus's Tesseract worker is not available on
serverless hosting). Only the first `MAX_PAGES` pages are read; the owner is told so.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field

from ezo_api.knowledge.parsers.pdf import parse_pdf

PDF_EMBED = re.compile(r"""PDFObject\.embed\(\s*["'](/pdffile/(\d{1,12}))["']""")
MAX_PDF_BYTES = 30 * 1024 * 1024
MAX_PAGES = 10
DPI = 110
"""Enough for printed Uzbek text; keeps ten pages well under providers' request limits."""


@dataclass(slots=True)
class PdfContent:
    text: str = ""
    images: list[bytes] = field(default_factory=list)
    pages: int = 0

    @property
    def partial(self) -> bool:
        return bool(self.images) and self.pages > len(self.images)


def pdf_path(html: str) -> str | None:
    found = PDF_EMBED.search(html)
    return found.group(1) if found else None


def read_pdf(data: bytes, *, max_pages: int = MAX_PAGES, dpi: int = DPI) -> PdfContent:
    parsed = parse_pdf(data, "act.pdf")  # ParseError for a damaged or locked file
    pages = int(parsed.metadata.get("pages") or 0)
    if not parsed.needs_ocr:
        return PdfContent(text=parsed.text, pages=pages)
    import pypdfium2 as pdfium

    document = pdfium.PdfDocument(data)
    images: list[bytes] = []
    try:
        for index in range(min(len(document), max_pages)):
            page = document[index]
            bitmap = page.render(scale=dpi / 72, grayscale=True)
            buffer = io.BytesIO()
            bitmap.to_pil().convert("L").save(buffer, format="JPEG", quality=70, optimize=True)
            images.append(buffer.getvalue())
            page.close()
    finally:
        document.close()
    return PdfContent(images=images, pages=pages)
