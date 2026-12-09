"""A staff list reads the same from every format offices send: .xlsx, old .xls (and the
HTML/XML files saved with an .xls name), CSV, a Word table and a PDF table."""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from docx import Document
from openpyxl import Workbook
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from ezo_api.dispatch.contacts import ContactsError, parse_contacts
from ezo_api.district.records import RecordsError, table_rows
from tests.ocr_fixtures import FONT

HEADER = ["F.I.Sh.", "Lavozimi", "Sohasi", "Guruh", "Telefon"]
PEOPLE = [
    ["Aliyev Madamin", "Hokim o'rinbosari", "Bandlik", "Rahbariyat", "998900000001"],
    ["Karimova Dilnoza", "Hokim yordamchisi", "Yangiobod MFY", "Hokim yordamchilari",
     "+998 90 000 00 02"],
    ["Тошев Ботир", "Ҳоким ёрдамчиси", "Навбаҳор МФЙ", "Hokim yordamchilari, Yoshlar",
     "998900000003"],
]  # fmt: skip
# Made once with LibreOffice (xlsx → "Excel 97-2003"), so it is a real BIFF8 workbook.
XLS = Path(__file__).parent.parent / "fixtures" / "xodimlar.xls"


def check(rows: list) -> None:  # type: ignore[type-arg]
    assert [r.name for r in rows] == ["Aliyev Madamin", "Karimova Dilnoza", "Тошев Ботир"]
    assert rows[0].position == "Hokim o'rinbosari (Bandlik)"
    assert rows[1].position == "Hokim yordamchisi (Yangiobod MFY)"
    assert rows[2].groups == ["Hokim yordamchilari", "Yoshlar"]
    assert [r.phone for r in rows] == ["998900000001", "998900000002", "998900000003"]


def test_old_excel_xls() -> None:
    check(parse_contacts(XLS.read_bytes(), "xodimlar.xls"))


def test_xlsx_with_the_wrong_name_is_read_by_its_contents() -> None:
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    for row in [HEADER, *PEOPLE]:
        sheet.append(row)
    out = io.BytesIO()
    book.save(out)
    check(parse_contacts(out.getvalue(), "xodimlar.xls"))


def test_word_table_split_over_two_tables() -> None:
    document = Document()
    document.add_paragraph("Xatirchi tuman hokimligi xodimlari")
    for part in ([HEADER, *PEOPLE[:2]], PEOPLE[2:]):
        table = document.add_table(rows=len(part), cols=len(HEADER))
        for r, row in enumerate(part):
            for c, value in enumerate(row):
                table.cell(r, c).text = value
        document.add_paragraph("")
    out = io.BytesIO()
    document.save(out)
    check(parse_contacts(out.getvalue(), "xodimlar.docx"))


def test_pdf_table() -> None:
    if "EzoTableFont" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("EzoTableFont", str(FONT)))
    buffer = io.BytesIO()
    page = canvas.Canvas(buffer, pagesize=A4)
    page.setFont("EzoTableFont", 8)
    page.drawString(30, 800, "Xatirchi tuman hokimligi xodimlari")
    y = 770
    for row in [HEADER, *PEOPLE]:
        for x, value in zip((30, 140, 240, 330, 470), row, strict=True):
            page.drawString(x, y, value)
        y -= 18
    page.save()
    check(parse_contacts(buffer.getvalue(), "xodimlar.pdf"))


def test_html_saved_as_xls() -> None:
    cells = "".join(
        "<tr>" + "".join(f"<td>{v}</td>" for v in row) + "</tr>" for row in [HEADER, *PEOPLE]
    )
    page = f'<html><head><meta charset="utf-8"></head><body><table>{cells}</table></body></html>'
    check(parse_contacts(page.encode(), "export.xls"))


def test_xml_spreadsheet_saved_as_xls() -> None:
    def row(values: list[str]) -> str:
        return "<Row>" + "".join(f'<Cell><Data ss:Type="String">{v}</Data></Cell>'
                                  for v in values) + "</Row>"  # fmt: skip

    body = "".join(row(r) for r in [HEADER, *PEOPLE])
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet" '
        'xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet">'
        f"<Worksheet ss:Name='Xodimlar'><Table>{body}</Table></Worksheet></Workbook>"
    )
    check(parse_contacts(xml.encode(), "export.xls"))


def test_semicolon_csv() -> None:
    text = "\n".join(";".join(r) for r in [HEADER, *PEOPLE])
    check(parse_contacts(text.encode("utf-8-sig"), "xodimlar.csv"))


def test_unreadable_files_say_what_to_upload() -> None:
    with pytest.raises(RecordsError) as error:
        table_rows(b"\x89PNG\r\n", "photo.png")
    assert error.value.code == "unsupported"
    with pytest.raises(ContactsError) as missing:
        parse_contacts(b"%PDF-1.4 broken", "list.pdf")
    assert missing.value.code == "bad_file"
