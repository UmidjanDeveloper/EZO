"""Staff lists whose column titles do not match their columns (all invented test data)."""

from __future__ import annotations

import io

import pytest
from openpyxl import Workbook

from ezo_api.dispatch.contacts import ContactsError, parse_contacts

PEOPLE = [
    ("Sinovqishloq", "TESTOV ALI VALIYEVICH", "(93)000-00-01"),
    ("Namunaobod", "MISOLOVA ZARINA TESTOVNA", "(94)000-00-02"),
    ("Yangiqishloq", "SOXTAYEV JO‘RABEK ALIYEVICH", "(90)000-00-03"),
]


def _xlsx(rows: list[list[object]]) -> bytes:
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    for row in rows:
        sheet.append(row)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def test_titles_shifted_by_one_column_are_read_by_their_values() -> None:
    # The hokim yordamchilari list: "F.I.Sh." stands over the row numbers, "PINFL" over the
    # mahalla, "telefon" over the names and a second "F.I.Sh." over the phones.
    rows = [["Ф.И.Ш", "ЖШШИР", "қўл телефони", "Ф.И.Ш"]]
    rows += [[float(n), m, name, phone] for n, (m, name, phone) in enumerate(PEOPLE, 1)]
    contacts = parse_contacts(_xlsx(rows), "yordamchilar.xlsx")
    assert [c.name for c in contacts] == [p[1] for p in PEOPLE]
    assert [c.phone for c in contacts] == ["998930000001", "998940000002", "998900000003"]
    assert [c.position for c in contacts] == [p[0] for p in PEOPLE]


def test_a_list_without_titles_still_reads_names_and_phones() -> None:
    rows = [[n, name, phone] for n, (_, name, phone) in enumerate(PEOPLE, 1)]
    contacts = parse_contacts(_xlsx(rows), "royxat.xlsx")
    assert [c.name for c in contacts] == [p[1] for p in PEOPLE]
    assert all(c.phone for c in contacts)


def test_row_numbers_are_never_imported_as_names() -> None:
    rows = [["F.I.Sh.", "Lavozim"]] + [[float(n), "Yordamchi"] for n in range(1, 5)]
    with pytest.raises(ContactsError) as caught:
        parse_contacts(_xlsx(rows), "royxat.xlsx")
    assert caught.value.code == "bad_columns"
