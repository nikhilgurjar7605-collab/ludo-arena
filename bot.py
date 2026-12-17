"""Entry point: python bot.py. Runs Telegram long polling plus a tiny Render health endpoint."""
import asyncio
import logging
import os
import sys

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import BotCommand
from dotenv import load_dotenv

import database as db
import handlers

load_dotenv()


async def _healthcheck(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    """Minimal HTTP endpoint so Render Web Services detect the process as healthy."""
    try:
        request_line = await reader.readline()
        while True:
            line = await reader.readline()
            if line in (b"\r\n", b"\n", b""):
                break
        parts = request_line.decode("latin-1", errors="replace").split()
        path = parts[1] if len(parts) >= 2 else "/"
        status = "200 OK" if path in ("/", "/health", "/healthz") else "404 Not Found"
        body = b"ok\n" if status.startswith("200") else b"not found\n"
        writer.write(
            f"HTTP/1.1 {status}\r\n"
            f"Content-Type: text/plain; charset=utf-8\r\n"
            f"Content-Length: {len(body)}\r\n"
            "Connection: close\r\n\r\n".encode("ascii") + body
        )
        await writer.drain()
    except (ConnectionError, asyncio.CancelledError):
        pass
    finally:
        writer.close()
        try:
            await writer.wait_closed()
        except ConnectionError:
            pass


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    token = os.getenv("BOT_TOKEN", "").strip()
    if not token:
        sys.exit("BOT_TOKEN is missing. Set it in Render Environment or in .env.")

    await db.init(os.getenv("DB_PATH", "startup_tycoon.db"))
    bot = Bot(token=token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()
    dp.include_router(handlers.router)
    health_server = None

    try:
        await bot.set_my_commands([
            BotCommand(command="start", description="Start or resume your startup"),
            BotCommand(command="menu", description="Open the main menu"),
            BotCommand(command="help", description="How to play"),
            BotCommand(command="rename", description="Rename your startup"),
            BotCommand(command="leaderboard", description="Richest founders"),
            BotCommand(command="invite", description="Invite friends for bonuses"),
        ])
        me = await bot.me()
        logging.info("Bot started as @%s", me.username)

        port = int(os.getenv("PORT", "10000"))
        health_server = await asyncio.start_server(_healthcheck, "0.0.0.0", port)
        logging.info("Render health endpoint listening on 0.0.0.0:%s", port)
        await dp.start_polling(bot)
    finally:
        if health_server is not None:
            health_server.close()
            await health_server.wait_closed()
        await db.close()
        await bot.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        pass
