"""Which chat messages start, confirm or ask about a Telegram dispatch."""

from __future__ import annotations

import pytest

from ezo_api.dispatch.intent import (
    is_cancel,
    is_confirm,
    wants_dispatch,
    wants_report_out,
    wants_status,
)
from ezo_api.jarvis.telegram import parse_update


@pytest.mark.parametrize(
    "text",
    [
        "Madamga ayt shu topshiriqni bugunoq bajarsin",
        "Madaminga aytib qo'y, ertaga soat 9 da kirsin",
        "Ertaga yig'ilish haqida barchaga xabar ber",
        "Juma kuni majlis bo'ladi, hammaga yetkaz",
        "Shahzodga xabar ber, soat 3 da kirsin",
        "Telegram orqali Botirga yoz: hisobotni yuborsin",
    ],
)
def test_dispatch_requests(text: str) -> None:
    assert wants_dispatch(text)


@pytest.mark.parametrize(
    "text",
    [
        "Menga ayt, bugun nima kun?",
        "Ertaga ayt",
        "Inglizchaga tarjima qilib ayt",
        "Madamga aytdim",  # a report of the past, not a request
        "Yig'ilish bayonnomasini tuz",
        "Bu haqda nima deysan?",
        "Downloads ichidagi eng oxirgi faylni PDF qilib Telegram orqali yubor",  # JARVIS
        "Telegram orqali yubor",  # nobody named
    ],
)
def test_not_dispatch_requests(text: str) -> None:
    assert not wants_dispatch(text)


def test_status_report_confirm_cancel() -> None:
    assert wants_status("Yig'ilishga kim keladi?") and wants_status("Kim kela olmaydi?")
    assert not wants_status("Salom, qalaysan?")
    assert wants_report_out("Yig'ilish hisobotini telegramimga yubor")
    assert not wants_report_out("Haftalik hisobot tayyorla")
    assert all(is_confirm(t) for t in ("Ha", "ha, yubor", "Yuboring", "Mayli"))
    assert not is_confirm("Ha, lekin matnni o'zgartir: ertaga emas, indinga")
    assert all(is_cancel(t) for t in ("Yo'q", "Bekor qil", "yuborma"))


def test_button_press_becomes_an_inbox_command_for_its_chat_only() -> None:
    pressed = parse_update({
        "update_id": 7,
        "callback_query": {"id": "q1", "data": "d:" + "a" * 32 + ":y", "from": {"first_name": "A"},
                           "message": {"date": 5, "chat": {"id": 42, "type": "private"}}},
    })  # fmt: skip
    assert pressed is not None
    assert (pressed.chat_id, pressed.text, pressed.callback_id) == (
        "42",
        "/cb d:" + "a" * 32 + ":y",
        "q1",
    )
    group = parse_update({
        "update_id": 8,
        "callback_query": {"id": "q2", "data": "x",
                           "message": {"chat": {"id": -1, "type": "group"}}},
    })  # fmt: skip
    assert group is not None and group.chat_id == ""  # skipped, but read past
    assert parse_update({"nothing": 1}) is None
