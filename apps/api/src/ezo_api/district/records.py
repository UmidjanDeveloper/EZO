"""Progress records from outside Hamroh: an Excel/CSV table or an official JSON API.

Both become the same `Record` (a person, their plan and their done count). Column and field
names differ between offices, so headers are recognised in Uzbek (Latin and Cyrillic),
Russian and English, and an API source names its own fields in the project settings.
Every value is data, never an instruction.
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass
from typing import Any

from ezo_api.core.text import normalize

MAX_ROWS = 5_000


class RecordsError(Exception):
    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(message)


@dataclass(frozen=True, slots=True)
class Record:
    name: str
    target: float | None = None
    done: float | None = None
    phone: str | None = None
    area: str = ""
    position: str = ""
    external_id: str | None = None


_HEADERS: dict[str, tuple[str, ...]] = {
    "name": ("f.i.sh", "fish", "fio", "ф.и.ш", "ф.и.о", "фио", "ism", "ismi", "mas'ul", "masul",
             "xodim", "full name", "name", "имя", "ходим", "масъул", "ijrochi", "исполнитель"),
    "phone": ("telefon", "tel", "phone", "телефон", "тел", "mobile", "raqam"),
    "area": ("mahalla", "mfy", "hudud", "sektor", "махалла", "ҳудуд", "район", "area", "участок"),
    "position": ("lavozim", "lavozimi", "position", "должность", "лавозим"),
    "target": ("reja", "plan", "rejada", "jami", "target", "план", "режа", "вазифа", "vazifa"),
    "done": ("bajarildi", "bajarilgan", "bajarilgani", "done", "fakt", "fact", "qilingan",
             "xatlov qilingan", "выполнено", "факт", "бажарилди", "бажарилган"),
    "external_id": ("id", "kod", "code", "jshshir", "pinfl", "табельный", "код"),
}  # fmt: skip


def phone_of(value: Any) -> str | None:
    """An Uzbek mobile number as 998XXXXXXXXX, or None."""
    digits = re.sub(r"\D", "", str(value or ""))
    if len(digits) == 9:
        digits = "998" + digits
    return digits if len(digits) == 12 and digits.startswith("998") else None


def number_of(value: Any) -> float | None:
    if value is None or value == "":
        return None
    if isinstance(value, int | float):
        return float(value)
    text = str(value).strip().replace(" ", "").replace(" ", "").replace(",", ".")
    text = text.rstrip("%")
    try:
        return float(text)
    except ValueError:
        return None


def _field_of(header: Any) -> str | None:
    norm = normalize(str(header or "")).strip(" :*.")
    if not norm:
        return None
    for field_name, names in _HEADERS.items():
        if norm in names:
            return field_name
    for field_name, names in _HEADERS.items():
        if any(len(n) > 3 and n in norm for n in names):
            return field_name
    return None


def _records(rows: list[list[Any]]) -> list[Record]:
    header_at, mapping = -1, {}
    for index, row in enumerate(rows[:10]):
        found = {i: f for i, cell in enumerate(row) if (f := _field_of(cell))}
        if "name" in found.values() and ({"done", "target"} & set(found.values())):
            header_at, mapping = index, found
            break
    if header_at < 0:
        raise RecordsError(
            "no_header",
            "The table needs a header row with a name column (F.I.Sh / Ism) and a plan "
            "(Reja) or done (Bajarildi) column.",
        )
    out: list[Record] = []
    for row in rows[header_at + 1 : header_at + 1 + MAX_ROWS]:
        values: dict[str, Any] = {}
        for i, field_name in mapping.items():
            if i < len(row) and field_name not in values:
                values[field_name] = row[i]
        name = " ".join(str(values.get("name") or "").split())[:160]
        if not name or normalize(name) in ("jami", "итого", "всего", "total"):
            continue
        out.append(
            Record(
                name=name,
                target=number_of(values.get("target")),
                done=number_of(values.get("done")),
                phone=phone_of(values.get("phone")),
                area=" ".join(str(values.get("area") or "").split())[:160],
                position=" ".join(str(values.get("position") or "").split())[:160],
                external_id=(str(values["external_id"]).strip()[:80] or None)
                if values.get("external_id") not in (None, "")
                else None,
            )
        )
    return out


def table_rows(data: bytes, filename: str) -> list[list[Any]]:
    """The raw rows of a table file: Excel (.xlsx, old .xls, and the HTML/XML files some
    systems save with an .xls name), CSV, a Word document's tables or a PDF's tables.

    The format is told from the bytes, not the name, because exported lists often carry
    the wrong extension.
    """
    lowered = filename.lower()
    if data.startswith(b"PK\x03\x04"):
        if b"word/document.xml" in data[:65536] or lowered.endswith(".docx"):
            return _docx_rows(data)
        return _xlsx_rows(data)
    if data.startswith(b"\xd0\xcf\x11\xe0"):
        if lowered.endswith(".doc"):
            raise RecordsError(
                "unsupported", "Old Word .doc files can't be read; save it as .docx."
            )
        return _xls_rows(data)
    if data.startswith(b"%PDF"):
        return _pdf_rows(data)
    head = data[:2048].lstrip(b"\xef\xbb\xbf \t\r\n").lower()
    if head.startswith((b"<?xml", b"<workbook", b"<ss:workbook")) and b"spreadsheet" in head:
        return _spreadsheetml_rows(data)
    if head.startswith((b"<!doctype html", b"<html", b"<table", b"<meta", b"<head")) or (
        lowered.endswith(".xls") and b"<table" in data[:65536].lower()
    ):
        return _html_rows(data)
    # Some systems save tab- or comma-separated text with an .xls name.
    if lowered.endswith((".csv", ".tsv", ".txt", ".xls")):
        return _csv_rows(data)
    raise RecordsError(
        "unsupported", "Upload an Excel (.xlsx, .xls), CSV, Word (.docx) or PDF file."
    )


def _xlsx_rows(data: bytes) -> list[list[Any]]:
    from openpyxl import load_workbook

    try:
        workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:  # openpyxl raises many types for broken files
        raise RecordsError("bad_file", "The Excel file could not be read.") from exc
    sheet = workbook.worksheets[0]
    rows = [list(r) for r in sheet.iter_rows(values_only=True, max_row=MAX_ROWS + 10)]
    workbook.close()
    return rows


def _xls_rows(data: bytes) -> list[list[Any]]:
    import xlrd

    try:
        book = xlrd.open_workbook(file_contents=data, on_demand=True)
        sheet = book.sheet_by_index(0)
        rows = [sheet.row_values(i) for i in range(min(sheet.nrows, MAX_ROWS + 10))]
        book.release_resources()
    except Exception as exc:  # xlrd raises its own and struct errors for broken files
        raise RecordsError("bad_file", "The Excel (.xls) file could not be read.") from exc
    return rows


def _csv_rows(data: bytes) -> list[list[Any]]:
    text = data.decode("utf-8-sig", errors="replace")
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t") if text.strip() else None
    except csv.Error:
        dialect = None
    reader = csv.reader(io.StringIO(text), dialect) if dialect else csv.reader(io.StringIO(text))
    return [list(row) for _, row in zip(range(MAX_ROWS + 10), reader, strict=False)]


def _docx_rows(data: bytes) -> list[list[Any]]:
    from ezo_api.documents.tables import docx_tables

    try:
        tables = docx_tables(data)
    except Exception as exc:  # python-docx raises many types for broken files
        raise RecordsError("bad_file", "The Word file could not be read.") from exc
    if not tables:
        raise RecordsError("no_table", "The Word file has no table; put the list in a table.")
    # A long list is often split over several tables (one per page): read them in order.
    return [row for table in tables for row in table.rows][: MAX_ROWS + 10]


MAX_PDF_PAGES = 40


def _pdf_rows(data: bytes) -> list[list[Any]]:
    import pypdfium2 as pdfium

    from ezo_api.documents.tables import detect_tables, pdf_words

    try:
        pdf = pdfium.PdfDocument(data)
        pages = len(pdf)
        pdf.close()
        rows: list[list[Any]] = []
        for page in range(1, min(pages, MAX_PDF_PAGES) + 1):
            words, _ = pdf_words(data, page)
            for table in detect_tables(words, source="pdf_text", page=page):
                rows.extend(table.rows)
            if len(rows) > MAX_ROWS:
                break
    except Exception as exc:  # PDFium raises its own errors for broken files
        raise RecordsError("bad_file", "The PDF file could not be read.") from exc
    if not rows:
        raise RecordsError(
            "no_table",
            "No table was found in the PDF (a scanned PDF has no text to read); "
            "upload the Excel or Word original if you have it.",
        )
    return rows[: MAX_ROWS + 10]


def _html_rows(data: bytes) -> list[list[Any]]:
    """The first table of an HTML page (what many systems export as “.xls”)."""
    from html.parser import HTMLParser

    class Tables(HTMLParser):
        def __init__(self) -> None:
            super().__init__(convert_charrefs=True)
            self.tables: list[list[list[str]]] = []
            self.depth = 0
            self.row: list[str] | None = None
            self.cell: list[str] | None = None

        def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
            if tag == "table":
                self.depth += 1
                if self.depth == 1:
                    self.tables.append([])
            elif self.depth == 1 and tag == "tr":
                self.row = []
            elif self.depth == 1 and tag in ("td", "th") and self.row is not None:
                self.cell = []
            elif tag == "br" and self.cell is not None:
                self.cell.append(" ")

        def handle_endtag(self, tag: str) -> None:
            if tag == "table":
                self.depth = max(0, self.depth - 1)
            elif self.depth == 1 and tag in ("td", "th") and self.cell is not None:
                if self.row is not None:
                    self.row.append(" ".join("".join(self.cell).split()))
                self.cell = None
            elif self.depth == 1 and tag == "tr" and self.row is not None:
                self.tables[-1].append(self.row)
                self.row = None

        def handle_data(self, text: str) -> None:
            if self.cell is not None:
                self.cell.append(text)

    text = _decode(data)
    parser = Tables()
    parser.feed(text)
    parser.close()
    tables = [t for t in parser.tables if t]
    if not tables:
        raise RecordsError("no_table", "The file has no table.")
    return [list(r) for r in max(tables, key=len)][: MAX_ROWS + 10]


def _spreadsheetml_rows(data: bytes) -> list[list[Any]]:
    """Excel 2003 XML (“XML Spreadsheet”), another format saved with an .xls name."""
    from defusedxml import ElementTree

    try:
        root = ElementTree.fromstring(data)
    except Exception as exc:  # defusedxml/ElementTree raise ParseError and others
        raise RecordsError("bad_file", "The Excel XML file could not be read.") from exc
    ns = "{urn:schemas-microsoft-com:office:spreadsheet}"
    sheet = root.find(f"{ns}Worksheet/{ns}Table")
    if sheet is None:
        raise RecordsError("no_table", "The file has no table.")
    rows: list[list[Any]] = []
    for row in sheet.findall(f"{ns}Row")[: MAX_ROWS + 10]:
        values: list[Any] = []
        for cell in row.findall(f"{ns}Cell"):
            index = cell.get(f"{ns}Index")
            if index and index.isdigit():
                values.extend([""] * (int(index) - 1 - len(values)))
            item = cell.find(f"{ns}Data")
            values.append("".join(item.itertext()).strip() if item is not None else "")
        rows.append(values)
    return rows


def _decode(data: bytes) -> str:
    head = data[:2048].lower()
    match = re.search(rb'charset=["\']?([\w-]+)', head)
    for encoding in [match.group(1).decode() if match else None, "utf-8", "cp1251"]:
        if not encoding:
            continue
        try:
            return data.decode(encoding.replace("utf8", "utf-8"))
        except (LookupError, UnicodeDecodeError):
            continue
    return data.decode("utf-8", errors="replace")


def from_table(data: bytes, filename: str) -> list[Record]:
    """Records from a table file (Excel, CSV, Word or PDF; see `table_rows`)."""
    return _records(table_rows(data, filename))


def _path(item: Any, path: str) -> Any:
    for part in [p for p in path.split(".") if p]:
        if isinstance(item, dict):
            item = item.get(part)
        elif isinstance(item, list) and part.isdigit() and int(part) < len(item):
            item = item[int(part)]
        else:
            return None
    return item


def from_api(body: Any, items_path: str, fields: dict[str, str]) -> list[Record]:
    """Records from an API's JSON body. `fields` maps name/target/done/phone/area/position/
    external_id to dotted paths inside each item."""
    items = _path(body, items_path) if items_path else body
    if not isinstance(items, list):
        raise RecordsError("bad_api_shape", f"The API answer has no list at «{items_path or '.'}».")
    if not fields.get("name"):
        raise RecordsError("bad_mapping", "The API field mapping needs at least “name”.")
    out: list[Record] = []
    for item in items[:MAX_ROWS]:

        def get(key: str, item: Any = item) -> Any:
            path = fields.get(key)
            return _path(item, path) if path else None

        name = " ".join(str(get("name") or "").split())[:160]
        if not name:
            continue
        external = get("external_id")
        out.append(
            Record(
                name=name,
                target=number_of(get("target")),
                done=number_of(get("done")),
                phone=phone_of(get("phone")),
                area=" ".join(str(get("area") or "").split())[:160],
                position=" ".join(str(get("position") or "").split())[:160],
                external_id=str(external).strip()[:80] if external not in (None, "") else None,
            )
        )
    return out
