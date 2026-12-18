"""Telegram user client. Only the desktop main process handles the session string."""
import asyncio
import json
import re
import sys

import segno
from telethon import TelegramClient, errors, types
from telethon.sessions import StringSession


def emit(**data):
    print(json.dumps(data), flush=True)


def receive():
    return json.loads(sys.stdin.buffer.readline())


def qr_data(url):
    return segno.make(url, micro=False).png_data_uri(scale=5, border=4)


async def conversation(client, job):
    username = job["username"]
    if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]{4,31}", username):
        return {"error": "username"}
    peer = await client.get_entity("@" + username)
    if not isinstance(peer, types.User) or peer.bot or peer.is_self or peer.deleted:
        return {"error": "private"}
    latest = next((m for m in await client.get_messages(peer, limit=25)
                   if not m.out and m.sender_id == peer.id and not m.action), None)
    context = dict(peer=str(peer.id), message=latest.id if latest else 0,
                   incoming=(latest.raw_text or "[Media]")[:4096] if latest else "",
                   date=latest.date.isoformat() if latest else "",
                   name=" ".join(filter(None, [peer.first_name, peer.last_name])))
    if job["action"] == "prepare":
        return context
    if job["action"] != "send" or any(context[k] != job["draft"].get(k)
                                      for k in ("peer", "message", "incoming", "date", "name")):
        return {"error": "changed"}
    reply = job["reply"].strip()
    if not 0 < len(reply) <= 2000:
        return {"error": "empty"}
    sent = await client.send_message(peer, reply, reply_to=context["message"] or None,
                                     parse_mode=None, link_preview=False)
    if not sent or not sent.id or not sent.out or sent.chat_id != peer.id:
        return {"error": "uncertain"}
    return {"sentId": sent.id, "sentAt": sent.date.isoformat()}


async def run(job):
    client = TelegramClient(StringSession(job.get("session")), int(job["id"]), job["hash"],
                            device_model="Hamroh Windows", connection_retries=1, request_retries=0,
                            flood_sleep_threshold=0, auto_reconnect=False)
    await client.connect()
    try:
        if job["action"] == "pair":
            qr = await client.qr_login()
            emit(qr=qr_data(qr.url))
            try:
                await qr.wait()
            except errors.SessionPasswordNeededError:
                emit(password=True)
                await client.sign_in(password=receive()["password"])
            me = await client.get_me()
            if not me or me.bot:
                return {"error": "login"}
            return {"session": client.session.save(), "account": me.username or me.first_name}
        if not await client.is_user_authorized():
            return {"error": "login"}
        if job["action"] == "logout":
            return {"revoked": await client.log_out()}
        return await conversation(client, job)
    finally:
        await client.disconnect()


if __name__ == "__main__":
    try:
        emit(**asyncio.run(run(receive())))
    except errors.FloodWaitError:
        emit(error="rate")
    except (errors.UsernameInvalidError, errors.UsernameNotOccupiedError):
        emit(error="username")
    except (errors.PasswordHashInvalidError, errors.ApiIdInvalidError, asyncio.TimeoutError):
        emit(error="login")
    except Exception:
        emit(error="network")
