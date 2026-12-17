"""Telegram handlers: commands and inline-button callbacks."""
from __future__ import annotations

import asyncio
import logging
import random
import time
from collections import defaultdict

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import CallbackQuery, Message

import database as db
import engine
import ui

log = logging.getLogger(__name__)
router = Router()
rng = random.Random()
_locks: dict[int, asyncio.Lock] = defaultdict(asyncio.Lock)


# ───────────────────────── helpers ─────────────────────────
async def show(event, text: str, kb=None) -> None:
    """Edit the current message (callbacks) or send a new one (commands)."""
    if isinstance(event, CallbackQuery):
        try:
            await event.message.edit_text(text, reply_markup=kb)
            return
        except TelegramBadRequest as e:
            if "message is not modified" in str(e):
                return
            log.debug("edit failed (%s), sending a new message", e)
        await event.message.answer(text, reply_markup=kb)
    else:
        await event.answer(text, reply_markup=kb)


async def bot_link(event, user_id: int) -> str:
    me = await event.bot.me()
    return f"https://t.me/{me.username}?start=ref_{user_id}"


async def show_home(event, p: engine.Player, lines=None) -> None:
    """Draw whatever screen fits the player's current state."""
    if p.status != "active":
        link = await bot_link(event, p.user_id)
        await show(event, ui.end_screen(p, lines), ui.end_kb(p, link))
    elif p.pending:
        await show(event, ui.offer_screen(p, lines), ui.offer_kb(p))
    else:
        await show(event, ui.dashboard(p, lines), ui.main_menu(p))


async def finish(cb: CallbackQuery, p: engine.Player, res: engine.ActionResult) -> None:
    """Persist the result of an action and draw the next screen."""
    if not res.ok:
        await cb.answer(res.error[:190], show_alert=True)
        await show_home(cb, p)
        return
    engine.refresh_valuation(p)
    await db.save_player(p)
    if p.status != "active":          # the game just ended -> log it for the leaderboards
        await db.add_history(p)
    await show_home(cb, p, res.lines)
    await cb.answer()


def guard(block_pending: bool = True):
    """Serialise per-user actions, load the player and make sure the game is active."""
    def deco(fn):
        async def wrapper(cb: CallbackQuery):
            async with _locks[cb.from_user.id]:
                p = await db.get_player(cb.from_user.id)
                if p is None:
                    await cb.answer("Send /start to create your startup!", show_alert=True)
                    return
                if p.status != "active":
                    await show_home(cb, p)
                    await cb.answer()
                    return
                engine.refresh_energy(p)
                if block_pending and p.pending:
                    await show_home(cb, p)
                    await cb.answer("Answer the investor first! 📨")
                    return
                await fn(cb, p)
        return wrapper
    return deco


def _parse_ref(args: str | None) -> int:
    if args and args.startswith("ref_") and args[4:].isdigit():
        return int(args[4:])
    return 0


async def _propose(event, ref: int, xp: int) -> None:
    i, j, k = engine.random_idea(rng)
    name, idea = engine.build_idea(i, j, k)
    await show(event, ui.proposal_text(name, idea, xp), ui.proposal_kb(i, j, k, ref))


# ───────────────────────── commands ─────────────────────────
@router.message(CommandStart())
async def cmd_start(m: Message, command: CommandObject):
    async with _locks[m.from_user.id]:
        p = await db.get_player(m.from_user.id)
        if p is None:                                   # brand-new player
            await _propose(m, _parse_ref(command.args), 0)
            return
        engine.refresh_energy(p)                        # active game or ended-game screen
        await show_home(m, p)


@router.message(Command("menu"))
async def cmd_menu(m: Message):
    async with _locks[m.from_user.id]:
        p = await db.get_player(m.from_user.id)
        if p is None:
            await m.answer("Send /start to create your startup!")
            return
        engine.refresh_energy(p)
        await show_home(m, p)


@router.message(Command("help"))
async def cmd_help(m: Message):
    await m.answer(ui.HELP_TEXT)


@router.message(Command("rename"))
async def cmd_rename(m: Message, command: CommandObject):
    async with _locks[m.from_user.id]:
        p = await db.get_player(m.from_user.id)
        if p is None or p.status != "active":
            await m.answer("You need an active startup first. Send /start")
            return
        name = (command.args or "").strip()[:24]
        if not name:
            await m.answer("Usage: /rename My Awesome Startup")
            return
        p.name = name
        await db.save_player(p)
        engine.refresh_energy(p)
        await show_home(m, p)


@router.message(Command("leaderboard"))
async def cmd_leaderboard(m: Message):
    await m.answer(ui.leaderboard_text("rich", await db.richest()), reply_markup=ui.leaderboard_kb("rich"))


@router.message(Command("invite"))
async def cmd_invite(m: Message):
    p = await db.get_player(m.from_user.id)
    link = await bot_link(m, m.from_user.id)
    await m.answer(ui.invite_screen(link, p.refs if p else 0), reply_markup=ui.back_kb())


# ───────────────────────── new startup flow ─────────────────────────
@router.callback_query(F.data.startswith("new:"))
async def cb_new(cb: CallbackQuery):
    parts = cb.data.split(":")
    uid = cb.from_user.id
    async with _locks[uid]:
        prev = await db.get_player(uid)
        if prev is not None and prev.status == "active":
            engine.refresh_energy(prev)
            await show_home(cb, prev)
            await cb.answer()
            return
        xp = prev.founder_xp if prev else 0
        if parts[1] == "r":                                   # (re)roll an idea
            await _propose(cb, int(parts[2]), xp)
            await cb.answer()
            return
        if parts[1] == "ok":                                  # confirm
            i, j, k, ref = (int(x) for x in parts[2:6])
            now = int(time.time())
            referrer = None
            if prev is None and ref and ref != uid:
                referrer = await db.get_player(ref)
            p = engine.new_player(uid, cb.from_user.first_name[:20], (i, j, k), prev, now,
                                  referred_by=ref if referrer else 0)
            await db.save_player(p)
            if referrer:
                referrer.refs += 1
                referrer.founder_xp += 5
                referrer.energy += 3
                await db.save_player(referrer)
                try:
                    await cb.bot.send_message(
                        ref, "👥 A friend just started a startup with your link! "
                             "You got <b>+3 ⚡ energy</b> and +5 Founder XP.")
                except (TelegramForbiddenError, TelegramBadRequest):
                    pass
            intro = ["🎉 <b>Your startup is born!</b>",
                     "Raise money, build product, survive the chaos. Good luck, founder."]
            await show_home(cb, p, intro)
            await cb.answer()


# ───────────────────────── menus ─────────────────────────
@router.callback_query(F.data == "menu")
@guard()
async def cb_menu(cb: CallbackQuery, p: engine.Player):
    await show_home(cb, p)
    await cb.answer()


@router.callback_query(F.data.in_({"mkt", "hire", "build", "risk"}))
@guard()
async def cb_group(cb: CallbackQuery, p: engine.Player):
    await show(cb, ui.group_screen(p, cb.data), ui.group_kb(p, cb.data))
    await cb.answer()


@router.callback_query(F.data.startswith("do:"))
@guard()
async def cb_do(cb: CallbackQuery, p: engine.Player):
    _, group, arg = cb.data.split(":")
    await finish(cb, p, engine.do_action(p, group, arg, rng))


# ───────────────────────── investors ─────────────────────────
@router.callback_query(F.data == "pitch")
@guard()
async def cb_pitch(cb: CallbackQuery, p: engine.Player):
    await finish(cb, p, engine.start_pitch(p, rng))


@router.callback_query(F.data.startswith("offer:"))
@guard(block_pending=False)
async def cb_offer(cb: CallbackQuery, p: engine.Player):
    await finish(cb, p, engine.resolve_offer(p, cb.data.split(":")[1], rng))


# ───────────────────────── daily / sell ─────────────────────────
@router.callback_query(F.data == "daily")
@guard()
async def cb_daily(cb: CallbackQuery, p: engine.Player):
    await finish(cb, p, engine.claim_daily(p, rng))


@router.callback_query(F.data == "sell")
@guard()
async def cb_sell(cb: CallbackQuery, p: engine.Player):
    engine.refresh_valuation(p)
    if p.valuation < engine.SELL_MIN_VALUATION:
        await cb.answer(f"Reach {engine.money(engine.SELL_MIN_VALUATION)} valuation first.", show_alert=True)
        return
    await show(cb, ui.sell_screen(p), ui.sell_kb())
    await cb.answer()


@router.callback_query(F.data == "sell:yes")
@guard()
async def cb_sell_yes(cb: CallbackQuery, p: engine.Player):
    await finish(cb, p, engine.sell_company(p, rng))


# ───────────────────────── leaderboard / invite ─────────────────────────
@router.callback_query(F.data.startswith("lb:"))
async def cb_leaderboard(cb: CallbackQuery):
    kind = cb.data.split(":")[1]
    rows = await db.richest() if kind == "rich" else await db.biggest_crashes()
    await show(cb, ui.leaderboard_text(kind, rows), ui.leaderboard_kb(kind))
    await cb.answer()


@router.callback_query(F.data == "invite")
async def cb_invite(cb: CallbackQuery):
    p = await db.get_player(cb.from_user.id)
    link = await bot_link(cb, cb.from_user.id)
    await show(cb, ui.invite_screen(link, p.refs if p else 0), ui.back_kb())
    await cb.answer()


# ───────────────────────── fallback ─────────────────────────
@router.message()
async def fallback(m: Message):
    p = await db.get_player(m.from_user.id)
    if p is None:
        await m.answer("Send /start to create your startup! 🚀")
        return
    async with _locks[m.from_user.id]:
        p = await db.get_player(m.from_user.id)
        engine.refresh_energy(p)
        await show_home(m, p)
