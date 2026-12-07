"""Follow-ups about a file attached a moment ago, and the number check on rebuilt tables."""

from __future__ import annotations

import pytest

from ezo_api.core.attachment_follow_up import _ALREADY_SENT, _FILE_WORDS, _is_complaint
from ezo_api.core.text import normalize
from ezo_api.documents.table_rebuild import clean, faithful, is_table_source


@pytest.mark.parametrize(
    "text",
    [
        "yubordimku mana tepada turibdi",
        "Yukladim-ku, ko'rmayapsanmi?",
        "Fayl tepada turibdi",
        "I already sent it above",
        "Я же отправил, выше",
    ],
)
def test_i_already_sent_it_is_a_complaint_that_reruns_the_request(text: str) -> None:
    assert _is_complaint(normalize(text))


@pytest.mark.parametrize(
    "text",
    [
        "Yubordim, endi uni qisqacha aytib ber",  # a new task about the file
        "Shu faylni ingliz tiliga tarjima qil",
        "Bugun ob-havo qanday?",
    ],
)
def test_a_new_request_is_not_a_complaint(text: str) -> None:
    assert not _is_complaint(normalize(text))


def test_official_is_not_a_picture() -> None:
    assert not _FILE_WORDS.search(normalize("Rasmiy xat yozib ber"))
    assert _FILE_WORDS.search(normalize("Rasmdagi matnni o'qi"))
    assert not _ALREADY_SENT.search(normalize("Rasmiy xat yozib ber"))


def test_a_faithful_rebuild_keeps_every_number_and_adds_none() -> None:
    source = "Tuman\nAholi\nG'ijduvon\n120500\nVobkent\n98300"
    good = "| Tuman | Aholi |\n|---|---|\n| G'ijduvon | 120500 |\n| Vobkent | 98300 |"
    assert faithful(source, good)
    assert not faithful(source, good + "\n| Jami | 218800 |")  # a computed total
    assert not faithful(source, good.replace("98300", "98 300"))  # changed digits
    assert not faithful(source, good.replace("| Vobkent | 98300 |", ""))  # a dropped value
    assert not faithful(source, "1. Tuman\n2. Aholi\n" + good)  # its own numbering


def test_helpers() -> None:
    assert is_table_source("Buxoro viloyati.xlsx") and not is_table_source("xat.pdf")
    assert clean("```markdown\n# A\n```") == "# A"
