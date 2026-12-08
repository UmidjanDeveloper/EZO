"""Web pages: main-content extraction with trafilatura (drops menus, ads, footers)."""

from __future__ import annotations

import json
import warnings

# trafilatura >= 2.4 imports urllib3's optional SOCKS support at import time. Without PySocks
# (Optimus does not use SOCKS proxies) urllib3 warns on stderr, which would break the document
# executor child's stderr contract (only its fixed JSON error code may appear there).
with warnings.catch_warnings():
    warnings.filterwarnings("ignore", message="SOCKS support in urllib3", category=Warning)
    import trafilatura

from ezo_api.documents.isolation import native_fixtures_allowed
from ezo_api.knowledge.parsers.base import ParsedDocument, ParseError, Section
from ezo_api.knowledge.parsers.html_text import parse_html_text
from ezo_api.knowledge.parsers.text import decode_text

DATE_PARAMS = {"extensive_search": False, "original_date": True}


def parse_html(data: bytes, filename: str) -> ParsedDocument:
    if not native_fixtures_allowed():
        return parse_html_text(data, filename)
    html = decode_text(data)
    result = trafilatura.extract(
        html,
        output_format="json",
        with_metadata=True,
        include_tables=True,
        favor_precision=True,
        # A page's date comes from its metadata (published time), never guessed from a year
        # in the text: "2026-yil 1-sentabr holatiga" is not a publication date of 2026-01-01.
        date_extraction_params=DATE_PARAMS,
    )
    if not result:
        raise ParseError("No readable text was found on the web page.")
    payload = json.loads(result)
    text = (payload.get("text") or "").strip()
    if not text:
        raise ParseError("No readable text was found on the web page.")
    metadata = {
        key: payload[key]
        for key in ("author", "date", "sitename", "hostname", "description")
        if payload.get(key)
    }
    return ParsedDocument(
        sections=[Section(text=text)], title=payload.get("title"), metadata=metadata
    )
