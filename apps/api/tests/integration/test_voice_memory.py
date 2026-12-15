"""Voice and memory: stale facts are replaced (with history), earlier chats, meetings and
tasks are recalled with dates, confidential data needs a fresh check, dialect speech is
understood, ElevenLabs survives passing failures, and meetings are split by speaker."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from datetime import date

import httpx
import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from ezo_api.core import dialect
from ezo_api.core.intent import classify_intent
from ezo_api.main import create_app
from ezo_api.memory import recall
from ezo_api.memory.slots import is_correction, slot_of
from ezo_api.voice import meeting
from ezo_api.voice.base import VoiceError
from ezo_api.voice.service import COOL_AFTER, COOL_SECONDS, VoiceService
from tests.conftest import make_settings
from tests.fakes import FakeProvider, FakeVoice
from tests.integration.helpers import stream_chat
from tests.integration.test_accounts import OWNER_TOKEN
from tests.unit.test_elevenlabs import adapter

WAV = b"RIFF\x24\x00\x00\x00WAVEfmt " + bytes(32)


# --- pure rules ---------------------------------------------------------------------


def test_slots_and_corrections() -> None:
    assert slot_of("Men Toshkentda yashayman") == "lives_in"
    assert slot_of("Foydalanuvchi Navoiyda yashaydi") == "lives_in"
    assert slot_of("Я живу в Москве") == "lives_in"
    assert slot_of("Men hokimiyatda ishlayman") == "works_at"
    assert slot_of("Men bosh mutaxassis bo'lib ishlayman") == "position"
    assert slot_of("Javoblarni rus tilida yoz") == "reply_language"
    assert slot_of("Mening sevimli rangim ko'k") == slot_of(
        "Foydalanuvchining sevimli rangi yashil"
    )
    assert slot_of("Men choyni yoqtiraman") is None
    assert is_correction("Aslida men qahvani yoqtiraman")
    assert is_correction("I no longer work there")
    assert not is_correction("Men qahvani yoqtiraman")


def test_dialect_reading_keeps_meaning_and_spares_nouns() -> None:
    reading = dialect.standardize("Hamroh, manga otchotni opkel, Xokimga zvonit qil")
    assert reading.text == "hamroh, menga hisobotni olib kel, hokimga qo'ng'iroq qil"
    # Navoiy/Xatirchi qipchoq and Toshkent present continuous.
    assert dialect.standardize("boratti, kelatman").text == "boryapti, kelyapman"
    assert dialect.standardize("nima qivossiz, o'qivoman").text == "nima qilyapsiz, o'qiyapman"
    assert dialect.standardize("Geldim, nimaga gerak?").text == "keldim, nega kerak?"
    # Spoken accusatives of nouns are not verbs.
    assert not dialect.standardize("Davlatti xizmatti hurmat qil").changed
    assert not dialect.standardize("Ertaga soat o'nda yig'ilish bor").changed
    # Intent rules see the literary word ("otchot" → "hisobot").
    result = classify_intent("Rayon bo'yicha otchotni ko'rsat")
    assert result.intent.value == "document"
    assert any("hisobot" in signal for signal in result.signals)


def test_recall_questions_and_date_windows() -> None:
    assert recall.wants_recall("O'tgan safar gaz quvuri haqida nima kelishgan edik?")
    assert recall.wants_recall("Planyorkada nima qaror qildik?")  # dialect → yig'ilishda
    assert recall.wants_recall("What did we decide in the meeting?")
    assert recall.wants_recall("Что мы решили по дороге?")
    assert not recall.wants_recall("Gaz quvuri qancha turadi?")
    today = date(2026, 12, 16)  # a Wednesday
    assert recall.window("kecha nima gaplashdik", today) == (date(2026, 12, 15),) * 2
    assert recall.window("o'tgan hafta", today) == (date(2026, 12, 7), date(2026, 12, 13))
    assert recall.window("last month", today) == (date(2026, 11, 1), date(2026, 11, 30))
    assert recall.topic_stems("Eslaysanmi, gaz quvuri haqida nima degan edim?") == {
        "gaz",
        "quvur",
    }


def test_meeting_turns_from_words_and_from_text() -> None:
    words = [
        {"text": "Assalomu", "type": "word", "speaker_id": "speaker_0", "start": 0, "end": 0.6},
        {"text": " ", "type": "spacing", "speaker_id": "speaker_0"},
        {"text": "alaykum.", "type": "word", "speaker_id": "speaker_0", "start": 0.6, "end": 1.2},
        {"text": "(kulgi)", "type": "audio_event", "speaker_id": "speaker_1"},
        {"text": "Gaz", "type": "word", "speaker_id": "speaker_1", "start": 1.5, "end": 1.9},
        {"text": " ", "type": "spacing", "speaker_id": "speaker_1"},
        {"text": "ulandi.", "type": "word", "speaker_id": "speaker_1", "start": 1.9, "end": 4.5},
    ]
    turns = meeting.segments_from_words(words)
    assert [(t.speaker, t.text) for t in turns] == [
        ("speaker_0", "Assalomu alaykum."),
        ("speaker_1", "Gaz ulandi."),
    ]
    stats = meeting.speakers(turns)
    assert stats[0]["id"] == "speaker_1" and stats[0]["seconds"] == 3.0

    pasted = meeting.parse_transcript(
        "[00:01] Hokim: Gaz masalasi qanday?\n"
        "Rahimov: 15-yanvargacha ulanadi.\n"
        "Uyshun mahallasi ham.\n"
        "SPEAKER_02: Mablag' ajratildi."
    )
    assert [s.speaker for s in pasted] == ["Hokim", "Rahimov", "SPEAKER_02"]
    assert pasted[1].text == "15-yanvargacha ulanadi. Uyshun mahallasi ham."
    notes = meeting.notes(pasted, {"SPEAKER_02": "Moliya bo'limi"})
    assert notes.splitlines()[-1] == "Moliya bo'limi: Mablag' ajratildi."
    assert all(s.start == s.end == 0 for s in pasted)  # one stamp only: times not guessed

    stamped = meeting.parse_transcript(
        "[00:00] Hokim: Gaz masalasi qanday?\n"
        "[00:09] Rahimov: Juma kuni ulanadi.\n"
        "[1:00:02] Hokim: Yaxshi."
    )
    assert [(s.start, s.end) for s in stamped] == [(0, 9), (9, 3602), (3602, 3603)]
    assert meeting.speakers(stamped)[0]["id"] == "Rahimov"
    shuffled = meeting.parse_transcript("[00:09] A: bir\n[00:01] B: ikki")
    assert all(s.end == 0 for s in shuffled)


# --- memory updates and recall in chat -------------------------------------------------


async def test_a_newer_fact_replaces_the_stale_one_and_can_be_undone(
    client: AsyncClient, fake_anthropic: FakeProvider
) -> None:
    await client.post("/api/personal/consent", json={"consent": True, "auto_memory": True})
    await stream_chat(client, message="Men Toshkentda yashayman.")
    first = (await client.get("/api/memories")).json()
    assert [m["content"] for m in first] == ["Men Toshkentda yashayman."]

    events = await stream_chat(client, message="Men endi Navoiyda yashayman.")
    metadata = events[-1][1]["message"]["metadata"]
    assert metadata["memories_updated"][0]["previous"] == "Men Toshkentda yashayman."
    memories = (await client.get("/api/memories")).json()
    assert len(memories) == 1  # replaced, not a second contradicting memory
    assert memories[0]["content"] == "Men endi Navoiyda yashayman."
    assert memories[0]["history"][0]["content"] == "Men Toshkentda yashayman."
    assert memories[0]["history"][0]["reason"] == "lives_in"

    # Only the current fact reaches the model.
    await stream_chat(client, message="Qayerda yashayman?")
    system = fake_anthropic.requests[-1].system or ""
    assert "Navoiyda" in system and "Toshkentda" not in system

    reverted = await client.post(f"/api/memories/{memories[0]['id']}/revert")
    assert reverted.status_code == 200, reverted.text
    assert reverted.json()["content"] == "Men Toshkentda yashayman."
    assert reverted.json()["history"] == []
    again = await client.post(f"/api/memories/{memories[0]['id']}/revert")
    assert again.status_code == 409 and again.json()["error"]["code"] == "no_history"


async def test_recall_finds_earlier_chats_meetings_and_tasks_with_dates(
    client: AsyncClient, app: FastAPI, fake_anthropic: FakeProvider
) -> None:
    from ezo_api.db.models import GovTask, Meeting, User

    await client.post("/api/personal/consent", json={"consent": True, "auto_memory": False})
    await stream_chat(client, message="Uyshun mahallasiga gaz quvurini 15-yanvargacha ulash kerak.")
    async with app.state.services.db.sessionmaker() as db:
        from sqlalchemy import select

        user = await db.scalar(select(User))
        assert user is not None
        meeting_row = Meeting(
            user_id=user.id,
            title="Kommunal yig'ilish",
            held_on=date(2026, 12, 14),
            notes="Gaz quvuri: Uyshun va Paxtakor mahallalari, pudratchi tanlandi.",
        )
        db.add(meeting_row)
        await db.flush()
        db.add(
            GovTask(
                user_id=user.id,
                number="T-2026-0042",
                meeting_id=meeting_row.id,
                title="Gaz quvuri ulanishini nazorat qilish",
                assignee_name="Rahimov A.",
                due_on=date(2027, 1, 15),
            )
        )
        await db.commit()

    found = await client.get("/api/memories/recall", params={"q": "gaz quvuri"})
    assert found.status_code == 200, found.text
    kinds = {hit["kind"] for hit in found.json()["hits"]}
    assert kinds == {"chat", "meeting", "task"}
    task = next(h for h in found.json()["hits"] if h["kind"] == "task")
    assert "Rahimov A." in task["snippet"] and "2027-01-15" in task["snippet"]

    events = await stream_chat(
        client, message="Eslaysanmi, yig'ilishda gaz quvuri bo'yicha nima kelishgan edik?"
    )
    system = fake_anthropic.requests[-1].system or ""
    assert "their own records that match" in system
    assert "Kommunal yig'ilish" in system and "2026-12-14" in system
    recalled = events[-1][1]["message"]["metadata"]["recalled"]
    assert recalled[0]["kind"] == "meeting"  # the question names a meeting

    # Without recall consent nothing is searched.
    await client.post("/api/personal/consent", json={"consent": False})
    off = (await client.get("/api/memories/recall", params={"q": "gaz quvuri"})).json()
    assert off == {"enabled": False, "hits": []}


async def test_dialect_turn_gets_a_literary_reading_in_the_prompt(
    client: AsyncClient, fake_anthropic: FakeProvider
) -> None:
    await stream_chat(client, message="Hamroh, manga otchotni opkel, nimaga kech qoldi?")
    system = fake_anthropic.requests[-1].system or ""
    assert "colloquial or dialect Uzbek" in system
    assert "otchotni = hisobotni" in system


# --- step-up for confidential data -----------------------------------------------------

ADMIN_PASS = "-".join(("Admin", "Navoiy", "2026"))


@pytest.fixture
async def token_app(database_url: str) -> AsyncIterator[FastAPI]:
    settings = make_settings(database_url, EZO_AUTH_MODE="token", EZO_API_TOKEN=OWNER_TOKEN)
    app = create_app(settings, providers={"anthropic": FakeProvider("anthropic")})
    yield app
    await app.state.services.db.dispose()


async def test_confidential_data_needs_a_fresh_check_on_this_sign_in(
    token_app: FastAPI,
) -> None:
    async with AsyncClient(transport=ASGITransport(app=token_app), base_url="http://t") as api:
        await _check_step_up(api, token_app)


async def _check_step_up(token_api: AsyncClient, app: FastAPI) -> None:
    setup = await token_api.post(
        "/api/auth/owner-setup", json={"setup_key": OWNER_TOKEN, "password": ADMIN_PASS}
    )
    assert setup.status_code == 200, setup.text
    auth = {"Authorization": "Bearer " + setup.json()["token"]}
    created = await token_api.post(
        "/api/memories", json={"content": "Pasport raqamim AA1234567"}, headers=auth
    )
    assert created.status_code == 201 and created.json()["sensitive"] is True
    memory_id = created.json()["id"]

    listed = (await token_api.get("/api/memories", headers=auth)).json()
    assert listed[0]["masked"] is True and "AA1234567" not in json.dumps(listed)
    for path in ("/api/memories/export", "/api/personal/memories/export"):
        denied = await token_api.get(path, headers=auth)
        assert denied.status_code == 403
        assert denied.json()["error"]["code"] == "step_up_required"
        assert denied.json()["error"]["method"] == "password"
    assert (
        await token_api.get(f"/api/memories/{memory_id}/reveal", headers=auth)
    ).status_code == 403

    status = (await token_api.get("/api/auth/step-up", headers=auth)).json()
    assert status["method"] == "password" and status["elevated"] is False
    wrong = await token_api.post("/api/auth/step-up", json={"password": "noto'g'ri"}, headers=auth)
    assert wrong.status_code == 401 and wrong.json()["error"]["code"] == "step_up_failed"
    ok = await token_api.post("/api/auth/step-up", json={"password": ADMIN_PASS}, headers=auth)
    assert ok.status_code == 200 and ok.json()["elevated"] is True

    assert (await token_api.get("/api/memories/export", headers=auth)).status_code == 200
    revealed = await token_api.get(f"/api/memories/{memory_id}/reveal", headers=auth)
    assert revealed.json()["content"] == "Pasport raqamim AA1234567"
    assert (await token_api.get("/api/memories", headers=auth)).json()[0]["masked"] is False

    # Another sign-in of the same account does not inherit the check.
    login = await token_api.post(
        "/api/auth/login", json={"email": "owner@ezo.local", "password": ADMIN_PASS}
    )
    other = {"Authorization": "Bearer " + login.json()["token"]}
    assert (await token_api.get("/api/memories/export", headers=other)).status_code == 403
    # The installation owner's API token is itself the strongest credential.
    owner = {"Authorization": "Bearer " + OWNER_TOKEN}
    assert (await token_api.get("/api/memories/export", headers=owner)).status_code == 200

    from sqlalchemy import select

    from ezo_api.db.models import AuditLog

    async with app.state.services.db.sessionmaker() as db:
        actions = set((await db.scalars(select(AuditLog.action))).all())
    assert {"account.step_up_failed", "account.step_up", "memory.reveal"} <= actions


async def test_step_up_uses_totp_when_the_account_has_one(database_url: str) -> None:
    from ezo_api.auth.totp import code
    from ezo_api.db.base import utcnow

    key = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
    settings = make_settings(
        database_url,
        EZO_AUTH_MODE="token",
        EZO_API_TOKEN=OWNER_TOKEN,
        EZO_ADMIN_PASSWORD=ADMIN_PASS,
        EZO_TOTP_KEYS={"owner@ezo.local": key},
    )
    app = create_app(settings, providers={"anthropic": FakeProvider("anthropic")})
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as client:
        counter = int(utcnow().timestamp()) // 30
        login = await client.post(
            "/api/auth/login",
            json={"email": "owner@ezo.local", "password": ADMIN_PASS, "otp": code(key, counter)},
        )
        assert login.status_code == 200, login.text
        auth = {"Authorization": "Bearer " + login.json()["token"]}
        status = (await client.get("/api/auth/step-up", headers=auth)).json()
        assert status["method"] == "totp"
        # The password alone does not open it, and a spent code cannot be replayed.
        assert (
            await client.post("/api/auth/step-up", json={"password": ADMIN_PASS}, headers=auth)
        ).status_code == 401
        replay = await client.post(
            "/api/auth/step-up", json={"otp": code(key, counter)}, headers=auth
        )
        assert replay.status_code == 401
        ok = await client.post(
            "/api/auth/step-up", json={"otp": code(key, counter + 1)}, headers=auth
        )
        assert ok.status_code == 200, ok.text
        assert (await client.get("/api/memories/export", headers=auth)).status_code == 200
    await app.state.services.db.dispose()


# --- voice stability and meetings --------------------------------------------------------


async def test_elevenlabs_retries_a_passing_failure_once_but_not_a_bad_request() -> None:
    calls: list[int] = []

    def flaky(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(503, json={"detail": {"status": "service_unavailable"}})
        return httpx.Response(200, json={"text": "Salom"})

    transcript = await adapter(flaky).transcribe(b"x" * 10, "audio/wav", "a.wav", "uz")
    assert transcript.text == "Salom" and len(calls) == 2

    refused: list[int] = []

    def bad(request: httpx.Request) -> httpx.Response:
        refused.append(1)
        return httpx.Response(400, json={"detail": {"status": "invalid_audio"}})

    with pytest.raises(VoiceError):
        await adapter(bad).transcribe(b"x" * 10, "audio/wav", "a.wav", "uz")
    assert len(refused) == 1


def _word(text: str, speaker: str, start: float, end: float) -> dict[str, object]:
    return {"text": text, "type": "word", "speaker_id": speaker, "start": start, "end": end}


async def test_elevenlabs_diarized_meeting_request() -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        assert b'name="diarize"\r\n\r\ntrue' in request.content
        assert b'name="num_speakers"\r\n\r\n2' in request.content
        return httpx.Response(
            200,
            json={
                "language_code": "uzb",
                "text": "Salom. Gaz ulandi.",
                "words": [
                    {
                        "text": "Salom.",
                        "type": "word",
                        "speaker_id": "speaker_0",
                        "start": 0,
                        "end": 1,
                    },
                    {"text": " ", "type": "spacing", "speaker_id": "speaker_0"},
                    {
                        "text": "Gaz",
                        "type": "word",
                        "speaker_id": "speaker_1",
                        "start": 1,
                        "end": 2,
                    },
                    {"text": " ", "type": "spacing", "speaker_id": "speaker_1"},
                    {
                        "text": "ulandi.",
                        "type": "word",
                        "speaker_id": "speaker_1",
                        "start": 2,
                        "end": 3,
                    },
                ],
            },
        )

    found = await adapter(handle).transcribe_meeting(b"x" * 10, "audio/wav", "uz", 2)
    assert found.diarized and found.language == "uz"
    assert [s.speaker for s in found.segments] == ["speaker_0", "speaker_1"]


async def test_a_failing_provider_rests_so_the_next_answers_first() -> None:
    bad, good = FakeVoice("elevenlabs", fail_kind="unavailable"), FakeVoice("openai")
    service = VoiceService([bad, good], [bad, good])
    now = [1000.0]
    service.clock = lambda: now[0]
    for _ in range(COOL_AFTER):
        result = await service.transcribe(b"x", "audio/wav", "a.wav", "uz")
        assert result.value.provider == "openai"
    assert service.health()["elevenlabs"]["state"] == "resting"
    before = len(bad.calls)
    result = await service.transcribe(b"x", "audio/wav", "a.wav", "uz")
    assert len(bad.calls) == before  # not waited on while resting
    assert [a.provider for a in result.attempts] == ["openai"]
    now[0] += COOL_SECONDS + 1
    await service.transcribe(b"x", "audio/wav", "a.wav", "uz")
    assert len(bad.calls) == before + 1  # tried again after the rest
    # A resting provider is still the last resort when everything else fails.
    lonely = VoiceService([bad])
    lonely.clock = service.clock
    lonely._health = service._health
    with pytest.raises(Exception):  # noqa: B017 - AllVoiceProvidersFailedError
        await lonely.transcribe(b"x", "audio/wav", "a.wav", "uz")
    assert len(bad.calls) == before + 2


class FakeDiarizer(FakeVoice):
    async def transcribe_meeting(
        self, audio: bytes, mime_type: str, language: str | None, num_speakers: int | None
    ) -> meeting.MeetingTranscript:
        return meeting.MeetingTranscript(
            [
                meeting.Segment("speaker_0", "Gaz masalasi qanday?", 0, 2),
                meeting.Segment("speaker_1", "15-yanvargacha ulanadi.", 2, 7),
            ],
            "uz",
            self.name,
            diarized=True,
        )


async def test_meeting_recording_needs_consent_and_returns_speakers(
    client: AsyncClient, app: FastAPI
) -> None:
    app.state.services.voice = VoiceService([FakeDiarizer("elevenlabs")])
    files = {"audio": ("m.wav", WAV, "audio/wav")}
    refused = await client.post("/api/voice/meeting", files=files)
    assert refused.status_code == 422
    assert refused.json()["error"]["code"] == "consent_required"

    done = await client.post(
        "/api/voice/meeting", files=files, data={"consent": "true", "speakers": "2"}
    )
    assert done.status_code == 200, done.text
    body = done.json()
    assert body["diarized"] is True
    assert [s["speaker"] for s in body["segments"]] == ["speaker_0", "speaker_1"]
    assert body["speakers"][0] == {
        "id": "speaker_1",
        "turns": 1,
        "words": 2,
        "seconds": 5.0,
        "share": 0.714,
    }

    # Without a diarizing provider: the plain transcript, honestly marked.
    app.state.services.voice = VoiceService([FakeVoice("openai", transcript="Bir ovoz")])
    plain = await client.post("/api/voice/meeting", files=files, data={"consent": "true"})
    assert plain.json()["diarized"] is False
    assert plain.json()["segments"][0]["text"] == "Bir ovoz"

    parsed = await client.post(
        "/api/voice/meeting/parse", json={"text": "Hokim: Boshlaymiz.\nRahimov: Tayyor."}
    )
    assert {s["id"] for s in parsed.json()["speakers"]} == {"Hokim", "Rahimov"}
