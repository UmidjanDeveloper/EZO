import asyncio
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock
from messenger import conversation, qr_data, types


class TestTelegram(unittest.TestCase):
    def test_offline(self):
        self.assertTrue(qr_data("tg://login?token=synthetic").startswith("data:image/png;base64,"))
        peer = types.User(id=55, first_name="Test")
        incoming = SimpleNamespace(out=False, sender_id=55, id=4, action=None,
                                   raw_text="Soat nechada?", date=datetime.now(timezone.utc))
        client = AsyncMock()
        client.get_entity.return_value = peer
        client.get_messages.return_value = [SimpleNamespace(out=True), incoming]
        job = {"action": "prepare", "username": "example"}
        draft = asyncio.run(conversation(client, job))
        self.assertEqual(draft["message"], 4)
        job.update(action="send", draft=draft, reply="15:00")
        incoming.raw_text = "Edited"
        self.assertEqual(asyncio.run(conversation(client, job)), {"error": "changed"})
        client.send_message.assert_not_called()
        incoming.raw_text = draft["incoming"]
        client.send_message.return_value = SimpleNamespace(out=True, id=6, chat_id=55, date=incoming.date)
        self.assertEqual(asyncio.run(conversation(client, job))["sentId"], 6)
        client.send_message.assert_awaited_once_with(peer, "15:00", reply_to=4, parse_mode=None, link_preview=False)
        peer.bot = True
        self.assertEqual(asyncio.run(conversation(client, job)), {"error": "private"})


if __name__ == "__main__":
    unittest.main()
