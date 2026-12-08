"""Which chat messages start, confirm or ask about a Telegram dispatch."""

from __future__ import annotations

import pytest

from ezo_api.dispatch.intent import (
    is_cancel,
    is_confirm,
    restates,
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
        "Umidga yubor: ertaga soat 9 da kirsin",
        "Botirga yozib qo'y, hisobotni kechiktirmasin",
        # Spoken (voice) forms: the verbal noun and quoted text.
        "Umidga \"Ertaga yig'ilish soat 9:00 larda bo'lishi\" haqida xabar yuborish.",
        "Madamga aytsangiz, hisobotni bugun bersin",
        "Telegram orqali Umidga ertaga soat 11:00 da yig'ilish borligini yozish.",
        "Ertaga soat 9:00 da yig'ilish borligini Umidga yetkazish.",
        "Telegram bot orqali Umidga ertaga soat 9:00 da yig'ilish borligini yozish.",
        "Ertaga majlis borligini Umidga yozib qo'y",
        # Dialect and pressure: questions to a person.
        "Umiddan so'ra nimaga topshirig'imni qimagan",
        "Umidga ayt davay tez tez hisobotni olib kelsin",
        "Madamdan so'rab qo'y, nega bugun kelmadi",
        "Umid nimaga topshiriqni qimagan, so'ra",
        "Bandlik bo'yicha o'rinbosarimdan surishtir, nega hisobot kechikdi",
        # As said: "yoz", "yetkaz", "ayt", "eslat".
        "Umidga yetkaz, ertaga soat 9 da yig'ilish",
        "Umidga eslat, ertaga soat 9 da yig'ilish bor",
        "Ertaga soat 9 da yig'ilish borligini Umidga eslat",
        "Umidga yoz, ertaga soat 9 da yig'ilish",
        "Umidga ayt, ertaga soat 9 da kirsin",
        # By role and by group.
        "Bandlik bo'yicha o'rinbosarimga ayt, ertagacha hisobot bersin",
        "70 ta hokim yordamchilariga ertaga majlis bo'lishini ayt",
        "Hamma mahalla raislariga ertaga soat 9 da yig'ilish borligini yetkaz",
        # Every way to say "pass it on to X": spellings, other verbs, the accusative.
        "Umiddan so'ra, nimaga bandlik bo'yicha ishlar yaxshi ketmayapti?",
        "Umidga yetqaz, hisobot kerak",
        "Umidga etkaz, ertaga kelsin",
        "Umidga bildir, yig'ilish bor",
        "Umidga buyur, ertaga kelsin",
        "Madaminga tushuntir, ertaga kechikmasin",
        "Umidga uqtir, ertaga keladi",
        "Umidni chaqir",
        # A Cyrillic live-voice transcript.
        "Умиддан сўра, нега ишлар суст кетяпти?",
        "Умидга айт, эртага келсин",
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
        "Menga yubor",
        "Umidga xabar yuborildimi?",
        "Mendan nimani so'ramoqchisan?",
        "Internetdan so'ra, dollar kursi qancha",
        "Nega osmon ko'k?",
        "Majlis bo'yicha hokimlikka xat yozib ber",
        "Yig'ilish bayonnomasini vazirlikka yuborish uchun tayyorla",
        "Kimga xabar yuborish mumkin?",
        "Hisobotni Umidga faylda yubor",  # a file: JARVIS
        "Buni chaqir",
        "Meni ertaga ogohlantir",
        "Xatlov bo'yicha orqada qolganlarni ogohlantir",  # District Center warnings
        "Yangi murojaat: Karimov Aziz, ko'cha chirog'i yonmayapti, Aliyevga topshirilsin",
        "Kelmaganlarni chaqir",
        "Менга айт, бугун нима кун?",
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


DRAFT = (
    "Ertangi yig'ilish Hurmatli Umidjon, ertaga soat 16:00 da Ushun mahallasida yig'ilish "
    "bo'lib o'tadi. Yig'ilishda ishtirok etishingizni so'raymiz. ertaga soat 16:00 da "
    "Ushun mahallasida"
)


@pytest.mark.parametrize(
    "text",
    [
        # How a live voice passes the owner's "ha" on to Optimus.
        "Umidjonga xabar yuborilsin: ertaga soat 16:00 da Ushun mahallasida yig'ilish.",
        "Umidjonga xabar yetkazilsin",
        "Xabarni yubor",
        "Ha, Umidjonga yuboring",
    ],
)
def test_a_send_order_that_repeats_the_draft_confirms_it(text: str) -> None:
    assert restates(text, DRAFT)


@pytest.mark.parametrize(
    "text",
    [
        "Umidga ayt, ertaga soat 10 da yig'ilish",  # a new time
        "Umidjonga yubor, boshqa yig'ilish ertaga",  # a new word
        "Botirga ham yuboring",  # a new person
        "Ertaga soat 16 da yig'ilish bormi?",  # a question, no send order
        "Ertaga soat 16:00 da Ushun mahallasida",  # no send order
    ],
)
def test_anything_new_is_not_a_confirmation(text: str) -> None:
    assert not restates(text, DRAFT)


def test_passive_orders_are_dispatch_requests() -> None:
    assert wants_dispatch("Umidjonga xabar yuborilsin: ertaga soat 16 da yig'ilish")
    assert wants_dispatch("Madamga aytilsin, hisobotni bugun topshirsin")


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


def test_shared_contact_counts_only_when_it_is_the_senders_own_number() -> None:
    def shared(user_id: int | None) -> str:
        item = parse_update({
            "update_id": 9,
            "message": {"date": 5, "chat": {"id": 42, "type": "private"}, "from": {"id": 42},
                        "contact": {"phone_number": "+998 90 000-00-01", "user_id": user_id}},
        })  # fmt: skip
        assert item is not None and item.chat_id == "42"
        return item.text

    assert shared(42) == "/contact 998900000001"
    assert shared(7) == "/contact-other"  # someone else's contact card
    assert shared(None) == "/contact-other"  # a typed-in contact without a Telegram account
