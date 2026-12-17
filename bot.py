"""Entry point:  python bot.py"""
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


async def main() -> None:
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    token = os.getenv("BOT_TOKEN", "").strip()
    if not token:
        sys.exit("BOT_TOKEN is missing. Copy .env.example to .env and paste your BotFather token.")

    await db.init(os.getenv("DB_PATH", "startup_tycoon.db"))
    bot = Bot(token=token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()
    dp.include_router(handlers.router)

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
    try:
        await dp.start_polling(bot)
    finally:
        await db.close()
        await bot.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        pass
