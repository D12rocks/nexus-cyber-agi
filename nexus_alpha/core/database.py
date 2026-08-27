"""
NEXUS ALPHA — core/database.py
SQLite persistence layer.
All trades, signals, and session summaries stored here.
Replaces the fragile nexus_trade_history.json approach.
"""

import sqlite3
import time
from pathlib import Path
from typing import Optional
from contextlib import contextmanager

from core.config import DB_FILE


@contextmanager
def _conn():
    con = sqlite3.connect(DB_FILE, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")   # safe for concurrent readers
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def init_db() -> None:
    Path(DB_FILE).parent.mkdir(parents=True, exist_ok=True)
    with _conn() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS signals (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            ts              REAL NOT NULL,
            symbol          TEXT NOT NULL,
            signal_type     TEXT,
            price           REAL,
            volume_surge    REAL,
            rsi             REAL,
            macd_cross      INTEGER,
            bb_breakout     INTEGER,
            supertrend      TEXT,
            adx             REAL,
            ai_confidence   REAL,
            ai_tier         INTEGER,
            regime          TEXT,
            sector          TEXT,
            action          TEXT,
            entry           REAL,
            sl              REAL,
            t1              REAL,
            t2              REAL,
            t3              REAL
        );

        CREATE TABLE IF NOT EXISTS orders (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            signal_id       INTEGER REFERENCES signals(id),
            symbol          TEXT NOT NULL,
            side            TEXT,
            qty             INTEGER,
            entry_price     REAL,
            fill_price      REAL,
            sl              REAL,
            t1              REAL,
            t2              REAL,
            t3              REAL,
            broker_order_id TEXT,
            status          TEXT DEFAULT 'PENDING',
            paper           INTEGER DEFAULT 0,
            ts_placed       REAL,
            ts_filled       REAL
        );

        CREATE TABLE IF NOT EXISTS exits (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id        INTEGER REFERENCES orders(id),
            symbol          TEXT,
            exit_price      REAL,
            exit_qty        INTEGER,
            reason          TEXT,
            gross_pnl       REAL,
            charges         REAL,
            net_pnl         REAL,
            ts_exit         REAL
        );

        CREATE TABLE IF NOT EXISTS sessions (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            date            TEXT UNIQUE,
            total_trades    INTEGER DEFAULT 0,
            wins            INTEGER DEFAULT 0,
            losses          INTEGER DEFAULT 0,
            gross_pnl       REAL DEFAULT 0,
            net_pnl         REAL DEFAULT 0,
            total_charges   REAL DEFAULT 0,
            gemini_calls    INTEGER DEFAULT 0,
            gemini_cost_inr REAL DEFAULT 0,
            max_drawdown    REAL DEFAULT 0,
            sharpe          REAL
        );

        CREATE INDEX IF NOT EXISTS idx_signals_symbol ON signals(symbol);
        CREATE INDEX IF NOT EXISTS idx_orders_symbol  ON orders(symbol);
        CREATE INDEX IF NOT EXISTS idx_exits_order    ON exits(order_id);
        """)


def log_signal(data: dict) -> int:
    with _conn() as con:
        cur = con.execute("""
            INSERT INTO signals (ts, symbol, signal_type, price, volume_surge, rsi,
                macd_cross, bb_breakout, supertrend, adx, ai_confidence, ai_tier,
                regime, sector, action, entry, sl, t1, t2, t3)
            VALUES (:ts, :symbol, :signal_type, :price, :volume_surge, :rsi,
                :macd_cross, :bb_breakout, :supertrend, :adx, :ai_confidence,
                :ai_tier, :regime, :sector, :action, :entry, :sl, :t1, :t2, :t3)
        """, {**{"ts": time.time(), "signal_type": None, "volume_surge": None,
                 "rsi": None, "macd_cross": None, "bb_breakout": None,
                 "supertrend": None, "adx": None, "ai_confidence": None,
                 "ai_tier": None, "regime": None, "sector": None,
                 "action": None, "entry": None, "sl": None,
                 "t1": None, "t2": None, "t3": None}, **data})
        return cur.lastrowid


def log_order(data: dict) -> int:
    with _conn() as con:
        cur = con.execute("""
            INSERT INTO orders (signal_id, symbol, side, qty, entry_price,
                fill_price, sl, t1, t2, t3, broker_order_id, status, paper,
                ts_placed, ts_filled)
            VALUES (:signal_id, :symbol, :side, :qty, :entry_price,
                :fill_price, :sl, :t1, :t2, :t3, :broker_order_id,
                :status, :paper, :ts_placed, :ts_filled)
        """, {**{"signal_id": None, "side": "BUY", "fill_price": None,
                 "broker_order_id": None, "status": "PENDING", "paper": 0,
                 "ts_placed": time.time(), "ts_filled": None}, **data})
        return cur.lastrowid


def log_exit(data: dict) -> None:
    with _conn() as con:
        con.execute("""
            INSERT INTO exits (order_id, symbol, exit_price, exit_qty,
                reason, gross_pnl, charges, net_pnl, ts_exit)
            VALUES (:order_id, :symbol, :exit_price, :exit_qty,
                :reason, :gross_pnl, :charges, :net_pnl, :ts_exit)
        """, {**{"ts_exit": time.time()}, **data})
        con.execute(
            "UPDATE orders SET status='EXITED' WHERE id=:order_id", data)


def get_win_rate(days: int = 30) -> dict:
    cutoff = time.time() - days * 86400
    with _conn() as con:
        row = con.execute("""
            SELECT COUNT(*) total,
                   SUM(CASE WHEN e.net_pnl > 0 THEN 1 ELSE 0 END) wins,
                   SUM(e.net_pnl) total_pnl,
                   SUM(e.charges) total_charges
            FROM exits e
            JOIN orders o ON e.order_id = o.id
            WHERE e.ts_exit > ?
        """, (cutoff,)).fetchone()
    total = row["total"] or 0
    wins  = row["wins"]  or 0
    return {
        "total":         total,
        "wins":          wins,
        "losses":        total - wins,
        "win_rate":      round(wins / total * 100, 1) if total else 0.0,
        "total_pnl":     round(row["total_pnl"]    or 0, 2),
        "total_charges": round(row["total_charges"] or 0, 2),
    }


def upsert_session(date_str: str, **kwargs) -> None:
    with _conn() as con:
        con.execute("""
            INSERT INTO sessions (date) VALUES (?) ON CONFLICT(date) DO NOTHING
        """, (date_str,))
        if kwargs:
            sets = ", ".join(f"{k} = {k} + :{k}" for k in kwargs)
            con.execute(f"UPDATE sessions SET {sets} WHERE date=:date",
                        {"date": date_str, **kwargs})
