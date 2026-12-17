"""
End-to-end test with a FAKE Telegram session (no internet, no token needed).

It sends /start, then presses random buttons from whatever keyboard the bot shows,
thousands of times, checking that nothing crashes and every message is valid.

    python tests/test_flow.py        (or: pytest)
"""
import asyncio
import os
import random
import sys
import time
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.base import BaseSession
from aiogram.enums import ParseMode
from aiogram.types import Chat, Message, Update, User

import database as db
import engine
import handlers


class FakeSession(BaseSession):
    """Pretends to be Telegram and remembers the last screen shown to each chat."""

    def __init__(self):
        super().__init__()
        self.screens = {}      # chat_id -> (text, [callback_data, ...])
        self.counter = 100
        self.sent = 0

    async def close(self):
        pass

    async def stream_content(self, *a, **k):
        raise NotImplementedError

    async def make_request(self, bot, method, timeout=None):
        name = type(method).__name__
        if name == "GetMe":
            return User(id=999, is_bot=True, first_name="Tycoon", username="TycoonBot")
        if name in ("SendMessage", "EditMessageText"):
            chat_id = method.chat_id
            assert len(method.text) <= 4096, "message too long"
            assert method.text.strip(), "empty message"
            buttons = []
            kb = method.reply_markup
            if kb is not None:
                for row in kb.inline_keyboard:
                    for b in row:
                        if b.callback_data:
                            assert len(b.callback_data.encode()) <= 64, b.callback_data
                            buttons.append(b.callback_data)
            if name == "SendMessage":
                self.counter += 1
            self.screens[chat_id] = (method.text, buttons)
            self.sent += 1
            return Message(message_id=self.counter, date=datetime.now(),
                           chat=Chat(id=chat_id, type="private"), text=method.text)
        return True   # AnswerCallbackQuery, SetMyCommands, ...


USER = {"id": 1, "is_bot": False, "first_name": "Tester"}


def _chat(uid):
    return {"id": uid, "type": "private"}


async def send_text(dp, bot, text, uid=1):
    msg = {"message_id": 1, "date": int(time.time()), "chat": _chat(uid),
           "from": {**USER, "id": uid}, "text": text}
    if text.startswith("/"):
        msg["entities"] = [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}]
    upd = Update.model_validate({"update_id": 1, "message": msg}, context={"bot": bot})
    await dp.feed_update(bot, upd)


async def press(dp, bot, data, uid=1):
    session = bot.session
    msg_id = session.counter
    cq = {"id": "1", "from": {**USER, "id": uid}, "chat_instance": "x", "data": data,
          "message": {"message_id": msg_id, "date": int(time.time()), "chat": _chat(uid),
                      "text": "old"}}
    upd = Update.model_validate({"update_id": 2, "callback_query": cq}, context={"bot": bot})
    await dp.feed_update(bot, upd)


async def run(steps=3000, seed=5):
    rnd = random.Random(seed)
    await db.init(":memory:")
    # infinite energy so the random walk keeps moving
    real_refresh = engine.refresh_energy
    engine.refresh_energy = lambda p, now=None: setattr(p, "energy", 5)
    handlers.rng.seed(seed)

    session = FakeSession()
    bot = Bot("123456:TEST", session=session,
              default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()
    dp.include_router(handlers.router)

    # commands before the player exists must not crash
    for cmd in ("/help", "/menu", "/leaderboard", "/invite", "/rename Rocket Socks", "random text"):
        await send_text(dp, bot, cmd)

    # onboarding: /start shows an idea, press "Let's go!"
    await send_text(dp, bot, "/start")
    assert session.screens[1][1], "no buttons shown after /start"
    first = [b for b in session.screens[1][1] if b.startswith("new:ok")]
    if first:
        await press(dp, bot, first[0])
    p = await db.get_player(1)
    assert p is not None and p.status == "active", "startup was not created"

    endings = {"ipo": 0, "crashed": 0, "acquired": 0}
    seen_roles = set()
    for _ in range(steps):
        text, buttons = session.screens[1]
        if "Offer:" in text:
            for role, meta in __import__("content").ROLES.items():
                if meta["icon"] in text:
                    seen_roles.add(role)
        if not buttons:
            await send_text(dp, bot, "/menu")
            continue
        # prefer "interesting" buttons so games actually progress
        choice = rnd.choice(buttons)
        if choice.startswith("sell") and rnd.random() < 0.9:
            choice = rnd.choice(buttons)
        before = await db.get_player(1)
        await press(dp, bot, choice)
        after = await db.get_player(1)
        if before.status == "active" and after.status != "active":
            endings[after.status] += 1
        # every so often poke commands too
        if rnd.random() < 0.02:
            await send_text(dp, bot, rnd.choice(["/menu", "/start", "/leaderboard", "hello"]))

    # a second user + referral link
    await send_text(dp, bot, "/start ref_1", uid=2)
    ok = [b for b in session.screens[2][1] if b.startswith("new:ok")]
    assert ok, "no proposal for user 2"
    await press(dp, bot, ok[0], uid=2)
    p2 = await db.get_player(2)
    assert p2 is not None and p2.referred_by == 1, "referral not recorded"

    engine.refresh_energy = real_refresh
    print(f"OK - {session.sent} messages rendered, endings seen: {endings}, "
          f"investor roles seen: {sorted(seen_roles)}")
    await db.close()


def test_flow():
    asyncio.run(run())


if __name__ == "__main__":
    asyncio.run(run())
