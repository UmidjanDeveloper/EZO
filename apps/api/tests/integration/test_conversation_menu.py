"""The history menu: rename, pin, archive and delete a conversation."""

from httpx import AsyncClient

from tests.fakes import FakeProvider
from tests.integration.helpers import stream_chat


async def _new(client: AsyncClient, text: str, conversation_id: str | None = None) -> str:
    events = await stream_chat(client, message=text, conversation_id=conversation_id)
    return events[0][1]["conversation_id"]


async def _titles(client: AsyncClient, *, archived: bool = False) -> list[str]:
    url = "/api/conversations" + ("?archived=true" if archived else "")
    return [c["title"] for c in (await client.get(url)).json()]


async def test_rename_pin_archive_and_delete(
    client: AsyncClient, fake_anthropic: FakeProvider
) -> None:
    first = await _new(client, "Birinchi suhbat")
    second = await _new(client, "Ikkinchi suhbat")
    assert await _titles(client) == ["Ikkinchi suhbat", "Birinchi suhbat"]

    renamed = await client.patch(f"/api/conversations/{first}", json={"title": "  Xatlov  "})
    assert renamed.status_code == 200 and renamed.json()["title"] == "Xatlov"

    # A pinned conversation goes to the top and stays there after newer activity.
    pinned = (await client.patch(f"/api/conversations/{first}", json={"pinned": True})).json()
    assert pinned["pinned_at"] is not None
    await _new(client, "Davomi", conversation_id=second)
    assert await _titles(client) == ["Xatlov", "Ikkinchi suhbat"]

    # Pinning does not count as activity: unpinning puts it back in its own place.
    await client.patch(f"/api/conversations/{first}", json={"pinned": False})
    assert await _titles(client) == ["Ikkinchi suhbat", "Xatlov"]

    # Archived: gone from the history, listed in the archive, still readable.
    archived = (await client.patch(f"/api/conversations/{second}", json={"archived": True})).json()
    assert archived["archived_at"] is not None and archived["pinned_at"] is None
    assert await _titles(client) == ["Xatlov"]
    assert await _titles(client, archived=True) == ["Ikkinchi suhbat"]
    messages = (await client.get(f"/api/conversations/{second}/messages")).json()
    assert len(messages) == 4

    # Writing in an archived conversation brings it back to the history.
    await _new(client, "Yana savol", conversation_id=second)
    assert await _titles(client) == ["Ikkinchi suhbat", "Xatlov"]
    assert await _titles(client, archived=True) == []

    assert (await client.delete(f"/api/conversations/{first}")).status_code == 204
    assert await _titles(client) == ["Ikkinchi suhbat"]
    assert (await client.get(f"/api/conversations/{first}")).status_code == 404


async def test_restore_from_archive(client: AsyncClient, fake_anthropic: FakeProvider) -> None:
    conversation = await _new(client, "Arxivdagi suhbat")
    await client.patch(f"/api/conversations/{conversation}", json={"archived": True})
    restored = await client.patch(f"/api/conversations/{conversation}", json={"archived": False})
    assert restored.json()["archived_at"] is None
    assert await _titles(client) == ["Arxivdagi suhbat"]


async def test_menu_cannot_touch_another_users_conversation(
    client: AsyncClient, fake_anthropic: FakeProvider
) -> None:
    response = await client.patch(
        "/api/conversations/00000000-0000-0000-0000-000000000001", json={"pinned": True}
    )
    assert response.status_code == 404
