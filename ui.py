"""Everything the player SEES: message texts and inline keyboards."""
from __future__ import annotations

import html
from urllib.parse import quote

from aiogram.types import InlineKeyboardButton as Btn
from aiogram.types import InlineKeyboardMarkup as Markup

import content
import engine
from engine import money

SEP = "━━━━━━━━━━━━━━"


def _bar(value: int, width: int = 10) -> str:
    filled = round(value / 100 * width)
    return "▰" * filled + "▱" * (width - filled)


def _who(row: dict) -> str:
    return html.escape(row.get("username") or "Founder")


def _report(lines) -> str:
    return "\n".join(lines) + f"\n\n{SEP}\n" if lines else ""


# ───────────────────────── onboarding ─────────────────────────
HELP_TEXT = (
    "🚀 <b>Fake Startup Tycoon: How to play</b>\n\n"
    "Run an absurd startup. Pitch wild investors, survive scandals and reach a "
    "<b>$1 billion IPO</b>, or crash in spectacular fashion.\n\n"
    "⚡ <b>Energy</b>: every action costs 1 energy (+1 every 20 min). One action = one week.\n"
    "💰 <b>Cash</b>: if it hits zero you go bankrupt.\n"
    "🔥 <b>Hype</b>: boosts revenue and valuation, but decays every week.\n"
    "😎 <b>Trust</b>: low trust means worse events.\n"
    "🛠 <b>Product</b>: your income engine. Higher levels = more revenue (and cost).\n"
    "👥 <b>Team</b>: +10% revenue each, but salaries raise your burn.\n"
    "🥧 <b>Equity</b>: every investor takes a slice. Own less, keep less.\n\n"
    "<b>Investors</b>\n"
    "🦈 Shark: big money, big bite\n🧘 Guru: loves hype\n"
    "😴 Boomer: wants real revenue\n🤡 Chaos: anything goes\n\n"
    "<b>Commands</b>\n/menu · /rename Name · /leaderboard · /invite · /help"
)


def proposal_text(name: str, idea: str, xp: int = 0) -> str:
    text = (f"🚀 <b>Fake Startup Tycoon</b>\n\nYour absurd startup idea:\n"
            f"💡 <b>{html.escape(idea)}</b>\n🏷 Name: <b>{html.escape(name)}</b>\n\n"
            f"Raise money from wild investors, dodge scandals and reach a $1B IPO "
            f"(or crash spectacularly).")
    if xp:
        text += f"\n\n🧬 Founder XP: {xp} (bonus starting cash applied)"
    return text


def proposal_kb(i: int, j: int, k: int, ref: int) -> Markup:
    return Markup(inline_keyboard=[[
        Btn(text="✅ Let's go!", callback_data=f"new:ok:{i}:{j}:{k}:{ref}"),
        Btn(text="🎲 Reroll idea", callback_data=f"new:r:{ref}"),
    ]])


# ───────────────────────── dashboard ─────────────────────────
def dashboard(p: engine.Player, lines=None) -> str:
    rev, bn = engine.revenue(p), engine.burn(p)
    net = rev - bn
    runway = engine.runway_weeks(p)
    runway_txt = "∞ (profitable)" if runway is None else f"{runway:.0f} weeks"
    warn = ""
    if runway is not None and runway < 4:
        warn = "\n🚨 <b>Runway critical!</b> Raise money or cut costs."
    energy_txt = f"{p.energy}/{engine.MAX_ENERGY}"
    if p.energy < engine.MAX_ENERGY:
        energy_txt += f" (next in {engine.duration(engine.seconds_to_next_energy(p))})"
    return (
        _report(lines)
        + f"🚀 <b>{html.escape(p.name)}</b> · <i>{html.escape(p.idea)}</i>\n"
        f"🏷 {engine.stage_name(p.valuation)} · Week {p.week}\n\n"
        f"💰 Cash: <b>{money(p.cash)}</b>\n"
        f"📈 Valuation: <b>{money(p.valuation)}</b>\n"
        f"🔥 Hype  {_bar(p.hype)} {p.hype}%\n"
        f"😎 Trust {_bar(p.trust)} {p.trust}%\n"
        f"🛠 Product Lv {p.product}   👥 Team {p.team}\n\n"
        f"📊 Revenue {money(rev)}/wk · Burn {money(bn)}/wk "
        f"({'+' if net >= 0 else '−'}{money(abs(net))})\n"
        f"⏳ Runway: {runway_txt}\n"
        f"🥧 You own {p.equity:.1f}% · net worth {money(engine.networth(p))}\n"
        f"⚡ Energy: {energy_txt}"
        f"{warn}"
    )


def main_menu(p: engine.Player) -> Markup:
    rows = [
        [Btn(text="💼 Pitch Investor", callback_data="pitch"),
         Btn(text="📣 Marketing", callback_data="mkt")],
        [Btn(text="👨‍💻 Hire", callback_data="hire"),
         Btn(text="🛠️ Build Product", callback_data="build")],
        [Btn(text="🎲 Risky Move", callback_data="risk"),
         Btn(text="🎁 Daily Reward", callback_data="daily")],
        [Btn(text="🏆 Leaderboard", callback_data="lb:rich"),
         Btn(text="👥 Invite Friends", callback_data="invite")],
    ]
    if p.valuation >= engine.SELL_MIN_VALUATION:
        rows.append([Btn(text="🤝 Sell Company", callback_data="sell")])
    return Markup(inline_keyboard=rows)


# ───────────────────────── sub-menus ─────────────────────────
def group_screen(p: engine.Player, group: str) -> str:
    g = content.GROUPS[group]
    hints = "\n".join(f"{label} - {hint}" for _, label, hint in g["options"])
    return (f"<b>{g['title']}</b>\n{g['intro']}\n\n{hints}\n\n"
            f"💰 Cash: {money(p.cash)}   ⚡ Energy: {p.energy}")


def group_kb(p: engine.Player, group: str) -> Markup:
    rows = []
    for key, label, _ in content.GROUPS[group]["options"]:
        price = engine.action_price(p, (group, key))
        suffix = f" · {money(price)}" if price else " · free"
        rows.append([Btn(text=label + suffix, callback_data=f"do:{group}:{key}")])
    rows.append([Btn(text="⬅️ Back", callback_data="menu")])
    return Markup(inline_keyboard=rows)


# ───────────────────────── investor offer ─────────────────────────
def offer_screen(p: engine.Player, lines=None) -> str:
    offer = engine.get_offer(p)
    role = content.ROLES[offer["role"]]
    amount, eq = offer["amount"], offer["equity"]
    implied = amount / (eq / 100)
    keep = p.equity * (1 - eq / 100)
    return (
        _report(lines)
        + f"{role['icon']} <b>{html.escape(offer['investor'])}</b> · {role['label']} "
          f"<i>({role['blurb']})</i>\n\n"
        f"“{engine.offer_line(p, offer)}”\n\n"
        f"💵 Offer: <b>{money(amount)}</b> for <b>{engine.pct(eq)}%</b>\n"
        f"🏷 Implied valuation: {money(implied)}\n"
        f"🥧 You would keep {keep:.1f}% of the company"
    )


def offer_kb(p: engine.Player) -> Markup:
    offer = engine.get_offer(p)
    row = [Btn(text="✅ Accept", callback_data="offer:accept")]
    if not offer.get("negotiated"):
        row.append(Btn(text="🤝 Negotiate", callback_data="offer:negotiate"))
    row.append(Btn(text="❌ Reject", callback_data="offer:reject"))
    return Markup(inline_keyboard=[row])


# ───────────────────────── endings ─────────────────────────
def _share_text(p: engine.Player) -> str:
    if p.status == "ipo":
        return (f"🔔 My startup {p.name} ({p.idea}) just IPO'd at {money(p.valuation)} "
                f"in Fake Startup Tycoon! Can you beat me?")
    if p.status == "acquired":
        return (f"🤝 I sold my startup {p.name} ({p.idea}) for {money(engine.payout(p))} "
                f"in Fake Startup Tycoon! Can you beat me?")
    return (f"💥 My startup {p.name} ({p.idea}) crashed after {p.week} weeks in "
            f"Fake Startup Tycoon. Peak valuation: {money(p.peak_val)}. Can you do worse?")


def end_screen(p: engine.Player, lines=None) -> str:
    stats = (f"⏱ Weeks: {p.week} · Peak valuation: {money(p.peak_val)}\n"
             f"🏷 Reached: {engine.stage_name(p.peak_val)}\n"
             f"🧬 +{engine.xp_for(p)} Founder XP (total {p.founder_xp})")
    name = html.escape(p.name)
    if p.status == "ipo":
        head = (f"🔔 <b>IPO! {name} goes public</b>\n\n{p.epitaph}\n\n"
                f"📈 Valuation: <b>{money(p.valuation)}</b>\n"
                f"🥧 You own {p.equity:.1f}% → net worth <b>{money(engine.payout(p))}</b>\n")
    elif p.status == "acquired":
        head = (f"🤝 <b>{name} was acquired</b>\n\n{p.epitaph}\n\n"
                f"💵 You cash out <b>{money(engine.payout(p))}</b> "
                f"({p.equity:.1f}% of {money(p.valuation * engine.ACQUIRE_FACTOR)})\n")
    else:
        head = (f"💥 <b>FAIL REPORT: {name}</b>\n<i>{html.escape(p.idea)}</i>\n\n"
                f"☠️ Cause of death: {p.epitaph}\n")
    return _report(lines) + head + "\n" + stats


def end_kb(p: engine.Player, link: str) -> Markup:
    share = f"https://t.me/share/url?url={quote(link)}&text={quote(_share_text(p))}"
    return Markup(inline_keyboard=[
        [Btn(text="🔁 New Startup", callback_data="new:r:0")],
        [Btn(text="📤 Share", url=share), Btn(text="🏆 Leaderboard", callback_data="lb:rich")],
    ])


# ───────────────────────── sell / leaderboard / invite ─────────────────────────
def sell_screen(p: engine.Player) -> str:
    cash_out = engine.networth(p) * engine.ACQUIRE_FACTOR
    return (f"🤝 <b>Sell {html.escape(p.name)}?</b>\n\n"
            f"A big corporation offers to buy you out at a discount "
            f"({int(engine.ACQUIRE_FACTOR * 100)}% of valuation).\n\n"
            f"💵 You would receive: <b>{money(cash_out)}</b>\n"
            f"This ends your current game.")


def sell_kb() -> Markup:
    return Markup(inline_keyboard=[[
        Btn(text="✅ Sell it", callback_data="sell:yes"),
        Btn(text="⬅️ Keep going", callback_data="menu"),
    ]])


def leaderboard_text(kind: str, rows: list) -> str:
    if kind == "rich":
        head = "🏆 <b>Richest Founders</b>\n"
        if not rows:
            return head + "\nNobody yet. Be the first!"
        lines = [f"{i}. {html.escape(r['name'])} ({_who(r)}) · {money(r['nw'])}"
                 + (" 📈" if r["live"] else "") for i, r in enumerate(rows, 1)]
        return head + "<i>📈 = still running</i>\n\n" + "\n".join(lines)
    head = "💥 <b>Hall of Failure</b>\n"
    if not rows:
        return head + "\nNo crashes yet. Give it time."
    lines = [f"{i}. {html.escape(r['name'])} ({_who(r)}) · peak {money(r['peak_val'])}, "
             f"died after {r['weeks']} wks" for i, r in enumerate(rows, 1)]
    return head + "\n" + "\n".join(lines)


def leaderboard_kb(kind: str) -> Markup:
    other = ("💥 Hall of Failure", "lb:fail") if kind == "rich" else ("🏆 Richest", "lb:rich")
    return Markup(inline_keyboard=[
        [Btn(text=other[0], callback_data=other[1])],
        [Btn(text="⬅️ Back", callback_data="menu")],
    ])


def invite_screen(link: str, refs: int) -> str:
    return ("👥 <b>Invite friends</b>\n\nShare your link. When a friend starts a startup:\n"
            f"• they get +{money(engine.REFERRAL_CASH)} starting cash\n"
            "• you get +3 energy and +5 Founder XP\n\n"
            f"🔗 {link}\n\nFriends invited so far: <b>{refs}</b>")


def back_kb() -> Markup:
    return Markup(inline_keyboard=[[Btn(text="⬅️ Back", callback_data="menu")]])
