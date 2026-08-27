"""
NEXUS ALPHA — core/alerts.py
Telegram + macOS notifications + terminal sound.
All non-blocking (fire-and-forget threads).
"""

import threading
import subprocess
import logging
import requests

from core.config import TELEGRAM_TOKEN, TELEGRAM_CHAT_ID, PAPER_TRADING

log = logging.getLogger("nexus.alerts")
_PREFIX = "📄[PAPER] " if PAPER_TRADING else ""


def _fire(fn, *args):
    threading.Thread(target=fn, args=args, daemon=True).start()


def _tg(text: str):
    if not (TELEGRAM_TOKEN and TELEGRAM_CHAT_ID):
        return
    try:
        requests.post(
            f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage",
            json={"chat_id": TELEGRAM_CHAT_ID, "text": text, "parse_mode": "HTML"},
            timeout=8)
    except Exception:
        pass


def _notify(title: str, body: str):
    try:
        subprocess.run(["osascript", "-e",
                        f'display notification "{body}" with title "{title}"'],
                       capture_output=True, timeout=5)
    except Exception:
        pass


def _sound(name: str = "Glass"):
    try:
        subprocess.run(["afplay", f"/System/Library/Sounds/{name}.aiff"],
                       capture_output=True, timeout=5)
    except Exception:
        pass


def buy_signal(symbol, price, confidence, reason, priority=3):
    emoji = "🚀" if priority <= 2 else "📊"
    msg = (f"{_PREFIX}{emoji} <b>BUY</b>: {symbol}\n"
           f"₹{price:.2f} | {int(confidence*100)}% conf | P{priority}\n{reason}")
    _fire(_tg, msg)
    _fire(_notify, f"Nexus — {symbol}", f"₹{price:.2f} P{priority}")
    if priority <= 2:
        _fire(_sound, "Glass")


def entry_executed(symbol, price, qty, sl):
    msg = (f"{_PREFIX}✅ <b>ENTERED</b>: {symbol}\n"
           f"₹{price:.2f} × {qty}  SL ₹{sl:.2f}")
    _fire(_tg, msg)
    _fire(_notify, f"Entered {symbol}", f"₹{price:.2f} × {qty}")
    _fire(_sound, "Ping")


def exit_trade(symbol, exit_price, net_pnl, reason):
    emoji = "✅" if net_pnl >= 0 else "❌"
    msg = (f"{_PREFIX}{emoji} <b>EXIT</b>: {symbol}\n"
           f"₹{exit_price:.2f}  Net ₹{net_pnl:+,.0f}  {reason}")
    _fire(_tg, msg)
    _fire(_notify, f"Exit {symbol}", f"₹{net_pnl:+.0f} {reason}")
    _fire(_sound, "Hero" if net_pnl >= 0 else "Basso")


def kill_switch(session_loss):
    _fire(_tg, f"🔴 <b>KILL SWITCH</b>  Loss ₹{session_loss:,.0f}")
    _fire(_notify, "KILL SWITCH", f"₹{session_loss:,.0f}")
    _fire(_sound, "Sosumi")


def approval_required(symbol, price, confidence, timeout_sec):
    _fire(_tg, (f"{_PREFIX}⏳ <b>APPROVE?</b> {symbol}\n"
                f"₹{price:.2f}  {int(confidence*100)}%  {timeout_sec}s"))
    _fire(_notify, f"Approve {symbol}?", f"₹{price:.2f} {timeout_sec}s")
    _fire(_sound, "Funk")


def eod_summary(session: dict):
    wr = round(session.get("wins", 0) /
               max(session.get("total_trades", 1), 1) * 100, 1)
    _fire(_tg, (f"{_PREFIX}📋 <b>EOD</b>\n"
                f"Trades: {session.get('total_trades',0)}  WR: {wr}%\n"
                f"Net ₹{session.get('net_pnl',0):+,.0f}  "
                f"Charges ₹{session.get('total_charges',0):,.0f}"))
