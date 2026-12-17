"""SQLite storage. The table is generated from the Player dataclass, so adding a
field to engine.Player automatically adds the column (no manual migrations)."""
from __future__ import annotations

import time
from dataclasses import fields

import aiosqlite

import engine

_conn: aiosqlite.Connection | None = None
_SQL_TYPES = {"int": "INTEGER", "float": "REAL", "str": "TEXT"}
_FIELDS = fields(engine.Player)
_NAMES = [f.name for f in _FIELDS]


def _tname(f) -> str:
    return f.type if isinstance(f.type, str) else f.type.__name__


async def init(path: str) -> None:
    global _conn
    _conn = await aiosqlite.connect(path)
    _conn.row_factory = aiosqlite.Row
    cols = ", ".join(
        f"{f.name} {_SQL_TYPES[_tname(f)]}" + (" PRIMARY KEY" if f.name == "user_id" else "")
        for f in _FIELDS
    )
    await _conn.execute(f"CREATE TABLE IF NOT EXISTS players ({cols})")
    cur = await _conn.execute("PRAGMA table_info(players)")
    existing = {row["name"] for row in await cur.fetchall()}
    for f in _FIELDS:
        if f.name not in existing:
            default = "''" if _tname(f) == "str" else "0"
            await _conn.execute(
                f"ALTER TABLE players ADD COLUMN {f.name} {_SQL_TYPES[_tname(f)]} DEFAULT {default}")
    await _conn.execute(
        """CREATE TABLE IF NOT EXISTS history (
               id INTEGER PRIMARY KEY AUTOINCREMENT,
               user_id INTEGER, username TEXT, name TEXT, idea TEXT, result TEXT,
               weeks INTEGER, peak_val REAL, payout REAL, ts INTEGER)""")
    await _conn.commit()


async def close() -> None:
    if _conn:
        await _conn.close()


async def get_player(user_id: int) -> engine.Player | None:
    cur = await _conn.execute("SELECT * FROM players WHERE user_id = ?", (user_id,))
    row = await cur.fetchone()
    if row is None:
        return None
    return engine.Player(**{k: row[k] for k in row.keys() if k in _NAMES})


async def save_player(p: engine.Player) -> None:
    values = []
    for f in _FIELDS:
        v = getattr(p, f.name)
        t = _tname(f)
        values.append(int(v) if t == "int" else float(v) if t == "float" else str(v))
    marks = ", ".join("?" for _ in _FIELDS)
    await _conn.execute(
        f"INSERT OR REPLACE INTO players ({', '.join(_NAMES)}) VALUES ({marks})", values)
    await _conn.commit()


async def add_history(p: engine.Player) -> None:
    await _conn.execute(
        "INSERT INTO history (user_id, username, name, idea, result, weeks, peak_val, payout, ts)"
        " VALUES (?,?,?,?,?,?,?,?,?)",
        (p.user_id, p.username, p.name, p.idea, p.status, p.week, p.peak_val,
         engine.payout(p), int(time.time())))
    await _conn.commit()


async def richest(limit: int = 10):
    cur = await _conn.execute(
        """SELECT name, username, nw, live FROM (
               SELECT name, username, valuation * equity / 100.0 AS nw, 1 AS live
                 FROM players WHERE status = 'active'
               UNION ALL
               SELECT name, username, payout AS nw, 0 AS live
                 FROM history WHERE result IN ('ipo', 'acquired')
           ) ORDER BY nw DESC LIMIT ?""", (limit,))
    return [dict(r) for r in await cur.fetchall()]


async def biggest_crashes(limit: int = 10):
    cur = await _conn.execute(
        "SELECT name, username, peak_val, weeks FROM history WHERE result = 'crashed' "
        "ORDER BY peak_val DESC LIMIT ?", (limit,))
    return [dict(r) for r in await cur.fetchall()]
