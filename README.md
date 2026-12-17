# 🚀 Fake Startup Tycoon: Telegram Bot

Run an absurd startup, pitch wild investors (Shark / Guru / Boomer / Chaos), survive
scandals and reach a **$1B IPO**, or crash spectacularly.
**No AI and no API keys:** every sentence is written by you in `content.py`.

## Run it (5 minutes)

1. In Telegram open **@BotFather** → `/newbot` → copy the token.
2. In this folder:
   ```bash
   python -m venv .venv && source .venv/bin/activate      # Windows: .venv\\Scripts\\activate
   pip install -r requirements.txt
   cp .env.example .env                                    # then paste your token into .env
   python bot.py
   ```
3. Open your bot in Telegram and send `/start`.

Optional: in @BotFather use `/setcommands` (the bot also sets them itself on start).

## How the game works

| Thing | Rule |
|---|---|
| ⚡ Energy | Every action costs 1 (max 5, +1 every 20 min). One action = one game week. |
| 💰 Cash | Each week: revenue minus burn. Below $0 → **bankrupt**. |
| 🔥 Hype | Boosts revenue and valuation; decays weekly. |
| 😎 Trust | Low trust → more bad events. |
| 🛠 Product level | Main income engine (costs and revenue grow ×1.45 per level). |
| 👥 Team | +10% revenue each, but salaries raise burn. |
| 🥧 Equity | Each investor takes a slice. Net worth = valuation × your equity. |
| 🏆 Win | Valuation ≥ **$1B** → IPO. You can also 🤝 sell the company from **$1M**. |
| 🧬 Founder XP | Earned at the end of each run; gives bonus starting cash next time. |
| 🎁 Daily | Cash + bonus energy + a random event, with a streak. |
| 👥 Invite | Friend gets +$5,000 cash; you get +3 energy and +5 XP. |

**Investor flow:** 💼 Pitch → the investor arrives with an offer line → you press
✅ Accept / 🤝 Negotiate / ❌ Reject → they answer with a line written for *that role and
that button*.

## Files

```
bot.py            starts the bot
content.py        ALL TEXT: investor lines, events, results, endings  ← edit this
engine.py         game rules and numbers (tuning knobs at the top)
handlers.py       Telegram commands and button callbacks
ui.py             message layouts and keyboards
database.py       SQLite storage (auto-migrates when you add fields)
simulate.py       balance simulator
check_content.py  validates content.py after you edit it
tests/test_flow.py  end-to-end test with a fake Telegram (no token needed)
```

## Adding your own lines

Open `content.py`. Investor lines live in six tables, each split by role:

| Table | When it is shown | Target lines per role |
|---|---|---|
| `INTRO` | Investor arrives with an offer | 10 |
| `ACCEPT` / `NEGOTIATE` / `REJECT` | You press that button | 10 each |
| `IMPROVED` | Negotiation worked, better offer | 5 |
| `WALKAWAY` | Negotiation failed, investor leaves | 5 |

Placeholders: `{startup}`, `{amount}`, `{equity}` (INTRO and IMPROVED must contain
`{amount}` and `{equity}`). Marketing / Hire / Build / Risky results have **3 lines per
outcome** and there are 30 random events, so add more to reach 10 where you want.
After editing run:

```bash
python check_content.py
```

## Tuning difficulty

Constants live at the top of `engine.py` (`LEVEL_GROWTH`, `BURN_GROWTH`, `EVENT_CHANCE`,
`ENERGY_REGEN_SECONDS`, ...). Then check the balance:

```bash
python simulate.py 300
```

Current tuning: a careful player reaches the IPO in roughly 60 actions (about 20 hours of
energy, so several days of play); random clicking nearly always goes bankrupt.

## Tests

```bash
python tests/test_flow.py
```

## Deploy 24/7

* **Docker:** `docker build -t startup-bot . && docker run -d --restart=always -e BOT_TOKEN=... -v bot-data:/data startup-bot`
* **VPS / systemd:** run `python bot.py` as a service. Back up the `.db` file.
* The bot uses long polling, so it needs no domain or webhook.

## Ideas for later

Image share cards (Pillow), Telegram Stars shop (extra energy, cosmetic themes), weekly
rival battles, more investor roles, a "stage unlock" system for actions.
