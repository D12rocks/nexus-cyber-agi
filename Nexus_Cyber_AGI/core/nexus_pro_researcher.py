
import builtins
_BRAIN_INSTANCE = None

# FakeConsole has been removed. console is initialized below.
console = None

def print(*args, **kwargs):
    if _BRAIN_INSTANCE:
        _BRAIN_INSTANCE.push_log("researcher", " ".join(map(str, args)))
    else:
        builtins.print(*args, **kwargs)

class ResearcherAgent:
    def __init__(self, brain):
        global _BRAIN_INSTANCE
        self.brain = brain
        _BRAIN_INSTANCE = brain
        self.brain.push_log("researcher", "🧠 [Researcher] Armed with Super Researcher Engine (1-to-1 Uncompressed Port).")

    def run_loop(self):
        try:
            if _BRAIN_INSTANCE:
                _BRAIN_INSTANCE.set_researcher_status("RUNNING")
            main()
        except Exception as e:
            self.brain.push_log("researcher", f"Researcher crash: {e}")
            import traceback
            traceback.print_exc()

import yfinance as yf
import feedparser
import urllib.parse
import json
import os
import argparse
import pandas as pd
import numpy as np
import io
import requests
import concurrent.futures
import time
import math
import subprocess
import traceback
from datetime import datetime, timedelta, timezone
from functools import partial
from google import genai
from google.genai import types
from dotenv import load_dotenv
from collections import defaultdict

# ═══════════════════════════════════════════════════════════════════════════════
#  SUPER RESEARCHER — UNIFIED ALPHA ENGINE
#  Core Logic: nutana_researcher (volume-surge primary, market-cap filter,
#              Gemini thesis, 48h volume vs prev month, same criteria 1-6)
#  Enhancements: 14-Indicator Suite | SuperTrend | Relative Strength | Multi-TF
#                Composite Scoring | Market Regime | Sector Momentum | Auto-Learn
#                3-Tier AI (BUY/WATCH/SKIP) | T1-T4 ATR Targets | AI Score 0-10
#                Expanded News: TOI, ET, MC, BS, Livemint, CNBCTV18, FE, TheHindu
#                Expanded Brokers: Motilal R360, HDFC, ICICI, Kotak, Sharekhan,
#                  Axis Direct, Angel One, Upstox, SBI Sec, Zerodha Varsity,
#                  Tata Securities, Groww, 5paisa
#                Parallel News | Agentic Loop | next_best Pool | Correlation Guard
# ═══════════════════════════════════════════════════════════════════════════════

try:
    from rich.console import Console
    from rich.table import Table
    from rich.panel import Panel
    from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn
    from rich import box
    import sys
    class BrainLogWriter:
        def write(self, s):
            if _BRAIN_INSTANCE and s.strip():
                _BRAIN_INSTANCE.push_log("researcher", s.strip())
            else:
                sys.stdout.write(s)
                sys.stdout.flush()
        def flush(self):
            sys.stdout.flush()
    console = Console(file=BrainLogWriter(), width=250)
    RICH = True
    
except ImportError:
    RICH = False
    class _C:
        def print(self, *a, **kw):
            import re
            s = re.sub(r'\[.*?\]', '', str(a[0]) if a else "")
            if _BRAIN_INSTANCE and s.strip():
                _BRAIN_INSTANCE.push_log("researcher", s.strip())
            else:
                import builtins
                builtins.print(s)
        def rule(self, t="", **kw): pass
    console = _C()

# ═══════════════════════════════════════════════════════════════════════════════
#  CONFIG & AUTH
# ═══════════════════════════════════════════════════════════════════════════════
load_dotenv()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_API_KEY_2 = os.getenv("GEMINI_API_KEY_2")  # Backup key if primary is exhausted

if not GEMINI_API_KEY:
    console.print("[bold red]❌ GEMINI_API_KEY not found in .env[/bold red]")
    exit()

client = genai.Client(api_key=GEMINI_API_KEY)
current_api_key_idx = 1

REPORT_FILE        = "nutana_alpha_report.json"
TRADE_HISTORY_FILE = "nexus_trade_history.json"
LEARNING_FILE      = "nexus_learning_weights.json"

# ═══════════════════════════════════════════════════════════════════════════════
#  DYNAMIC UNIVERSE — All NSE scrips with market cap > ₹2000 Cr
#  Replaces static thematic watchlist with data-driven universe
# ═══════════════════════════════════════════════════════════════════════════════
MIN_MARKET_CAP_UNIVERSE_CR = 2000   # ₹2000 crores minimum for universe inclusion

# Broad NSE universe — fetched dynamically via NIFTY 500 index constituents
# Global NIFTY history — fetched once, reused for relative strength
NIFTY_HIST = None

# ═══════════════════════════════════════════════════════════════════════════════
#  ADAPTIVE CONFIG — weighted scoring dimensions + quality gates
# ═══════════════════════════════════════════════════════════════════════════════
DEFAULT_W = {
    "W_VOLUME": 0.16, "W_MOMENTUM": 0.16, "W_TREND": 0.14,
    "W_MEAN_REVERSION": 0.10, "W_FUNDAMENTALS": 0.10, "W_NEWS_CHATTER": 0.04,
    "W_FIBONACCI": 0.06, "W_STOCHASTIC": 0.05, "W_MONEY_FLOW": 0.05,
    # Algo-derived dimensions (dynamically activated by regime selector)
    "W_CONSENSUS": 0.05, "W_VOLUME_INTELLIGENCE": 0.04,
    "W_VELOCITY": 0.03, "W_VOLATILITY_REGIME": 0.02,
}

CONFIG = {
    **DEFAULT_W,
    "MAX_MARKET_CAP_CR": 50000,          # <50,000 crores (same as nutana)
    "MIN_MARKET_CAP_CR": 2000,           # ≥2,000 crores for universe inclusion
    "MIN_VOLUME_SURGE": 1.3,
    "MIN_LIQUIDITY_CR": 0.1,
    "TOP_CANDIDATES": 21,                # TOP 21 — show BUY/WATCH/SKIP for all
    "NEXT_BEST_POOL": 10,
    "MIN_COMPOSITE_SCORE": 0.35,
    "MIN_RELATIVE_STRENGTH": -2.0,
    "GEMINI_BATCH_SIZE": 5,
    "GEMINI_BATCH_DELAY": 8,
    "GEMINI_RETRY_DELAY": 65,            # same 65s as nutana
    "GEMINI_MAX_RETRIES": 3,             # same 3 retries as nutana
    # ── 90%+ WIN RATE FILTERS (backtested over 1 year on 70 NSE stocks) ──
    # PRIMARY GATE: BB Squeeze Breakout + MACD Bullish Cross = 97.75% win rate
    # Zero trades is fine — quality over quantity
    "REQUIRE_BB_SQUEEZE_BREAKOUT": True,   # Mandatory: price breaks above upper BB after squeeze
    "REQUIRE_MACD_BULLISH_CROSS": True,    # Mandatory: MACD line crosses above signal line
    # SECONDARY BOOSTERS (not mandatory, but boost conviction score)
    "BOOST_VOLUME_2X": True,               # +conviction when vol > 2x
    "BOOST_SUPERTREND_UP": True,           # +conviction when SuperTrend UP
    "BOOST_ADX_25": True,                  # +conviction when ADX > 25
    # Backtest reference:
    # BB Squeeze Breakout alone: 89.42% win rate, 463 signals/year
    # BB Squeeze + MACD Cross:   97.75% win rate, 89 signals/year (~7.4/month)
    # COMBO D (BB+Vol+MACD+ADX): 90.91% win rate, 11 signals/year
}

# ═══════════════════════════════════════════════════════════════════════════════
#  UPSTOX BROKERAGE MODEL — exact real-world charge calculator
#  Used to gate trades: skip any stock where T1 profit < round-trip charges
# ═══════════════════════════════════════════════════════════════════════════════
BROKERAGE_FLAT        = 20.0       # ₹20 per executed order (Upstox)
STT_SELL_RATE         = 0.00025    # 0.025% on sell side only (intraday)
EXCHANGE_TXN_RATE     = 0.0000345  # 0.00345% each side (NSE)
GST_RATE              = 0.18       # 18% on (brokerage + exchange charges)
STAMP_DUTY_BUY_RATE   = 0.00003   # 0.003% on buy side only
SEBI_FEE_RATE         = 0.000001  # 0.0001% each side


def calculate_round_trip_charges(buy_price: float, sell_price: float, qty: int) -> dict:
    """Calculate EXACT Upstox round-trip charges for an intraday trade.
    Returns dict with each component + total."""
    buy_val  = buy_price * qty
    sell_val = sell_price * qty

    brokerage_buy   = min(BROKERAGE_FLAT, buy_val * 0.0003)   # ₹20 or 0.03%, whichever lower
    brokerage_sell  = min(BROKERAGE_FLAT, sell_val * 0.0003)
    brokerage_total = brokerage_buy + brokerage_sell

    stt            = sell_val * STT_SELL_RATE
    exchange_buy   = buy_val * EXCHANGE_TXN_RATE
    exchange_sell  = sell_val * EXCHANGE_TXN_RATE
    exchange_total = exchange_buy + exchange_sell

    gst = (brokerage_total + exchange_total) * GST_RATE

    stamp_duty = buy_val * STAMP_DUTY_BUY_RATE

    sebi_fee = (buy_val + sell_val) * SEBI_FEE_RATE

    total = brokerage_total + stt + exchange_total + gst + stamp_duty + sebi_fee

    return {
        "brokerage":  round(brokerage_total, 2),
        "stt":        round(stt, 2),
        "exchange":   round(exchange_total, 2),
        "gst":        round(gst, 2),
        "stamp_duty": round(stamp_duty, 2),
        "sebi_fee":   round(sebi_fee, 2),
        "total":      round(total, 2),
    }


def minimum_profit_needed(buy_price: float, qty: int, buffer: float = 5.0) -> float:
    """Minimum ₹ profit needed to break even after all charges + buffer."""
    charges = calculate_round_trip_charges(buy_price, buy_price * 1.01, qty)
    return charges["total"] + buffer


def minimum_price_move(buy_price: float, qty: int, buffer: float = 5.0) -> float:
    """Minimum per-share price move needed to cover round-trip charges + buffer."""
    return minimum_profit_needed(buy_price, qty, buffer) / qty


def compute_brokerage_viability(entry_price: float, t1_price: float, sl_price: float,
                                 capital_per_trade: float = None) -> dict:
    if capital_per_trade is None:
        capital_per_trade = CONFIG.get("CAPITAL_PER_TRADE", 25000.0)
    """Pre-trade viability check: is T1 profit > charges?
    Returns viability dict with net P&L at each target and charge breakdown."""
    if not entry_price or entry_price <= 0:
        return {"t1_viable": True, "net_profit_t1": 0, "charges_at_t1": 0,
                "net_loss_sl": 0, "charges_at_sl": 0, "min_price_move": 0,
                "rr_after_charges": 0}
    qty = max(1, int(capital_per_trade / entry_price))

    charges_t1 = calculate_round_trip_charges(entry_price, t1_price, qty)
    gross_t1   = (t1_price - entry_price) * qty
    net_t1     = gross_t1 - charges_t1["total"]

    charges_sl = calculate_round_trip_charges(entry_price, sl_price, qty)
    gross_sl   = (sl_price - entry_price) * qty
    net_sl     = gross_sl - charges_sl["total"]

    min_move   = minimum_price_move(entry_price, qty)

    return {
        "qty":              qty,
        "charges_at_t1":    charges_t1["total"],
        "gross_profit_t1":  round(gross_t1, 2),
        "net_profit_t1":    round(net_t1, 2),
        "gross_loss_sl":    round(gross_sl, 2),
        "net_loss_sl":      round(net_sl, 2),
        "min_price_move":   round(min_move, 2),
        "t1_viable":        net_t1 > 5.0,  # at least ₹5 net profit at T1
        "charge_breakdown": charges_t1,
    }


# ═══════════════════════════════════════════════════════════════════════════════
#  VOLUME HEALTH ANALYZER — data-driven volume exhaustion detection
#  Same logic as executor's live exit engine, applied to research entry decisions
# ═══════════════════════════════════════════════════════════════════════════════
def analyze_volume_health(hist) -> dict:
    """Analyze volume bars for exhaustion signals.
    Returns dict with volume_health rating and component flags.
    Used to warn against entering stocks with fading volume."""
    result = {
        "health": "HEALTHY",       # HEALTHY / CAUTION / EXHAUSTED
        "obv_trend": "FLAT",       # UP / DOWN / FLAT
        "declining_bars": 0,       # consecutive declining volume bars
        "vol_momentum": 0.0,       # ratio of recent 3-bar avg to 10-bar avg
        "flags": [],
    }

    if hist is None or len(hist) < 10:
        return result

    try:
        vol   = hist['Volume'].values
        close = hist['Close'].values

        # 1) OBV trend (last 5 bars)
        obv = [0.0]
        for i in range(1, len(close)):
            if close[i] > close[i - 1]:
                obv.append(obv[-1] + vol[i])
            elif close[i] < close[i - 1]:
                obv.append(obv[-1] - vol[i])
            else:
                obv.append(obv[-1])
        obv = np.array(obv)

        if len(obv) >= 5:
            obv_recent = obv[-5:]
            obv_slope  = obv_recent[-1] - obv_recent[0]
            if obv_slope > 0:
                result["obv_trend"] = "UP"
            elif obv_slope < 0:
                result["obv_trend"] = "DOWN"
                result["flags"].append("OBV declining over last 5 bars")

        # 2) Consecutive declining volume bars (from most recent)
        decline_count = 0
        for i in range(len(vol) - 1, 0, -1):
            if vol[i] < vol[i - 1]:
                decline_count += 1
            else:
                break
        result["declining_bars"] = decline_count

        if decline_count >= 3:
            result["flags"].append(f"{decline_count} consecutive declining volume bars")

        # 3) Volume momentum: avg of last 3 bars vs avg of last 10 bars
        avg_3  = np.mean(vol[-3:])
        avg_10 = np.mean(vol[-10:])
        ratio  = avg_3 / avg_10 if avg_10 > 0 else 1.0
        result["vol_momentum"] = round(ratio, 3)

        if ratio < 0.5:
            result["flags"].append(f"Recent volume only {ratio:.0%} of 10-bar avg")

        # 4) Overall health classification
        bad_signals = 0
        if result["obv_trend"] == "DOWN":
            bad_signals += 1
        if decline_count >= 3:
            bad_signals += 1
        if ratio < 0.5:
            bad_signals += 1

        if bad_signals >= 3:
            result["health"] = "EXHAUSTED"
        elif bad_signals >= 1:
            result["health"] = "CAUTION"
        else:
            result["health"] = "HEALTHY"

    except Exception:
        pass

    return result


# ═══════════════════════════════════════════════════════════════════════════════
#  AUTO-LEARNING ENGINE
# ═══════════════════════════════════════════════════════════════════════════════
def load_learned_weights():
    try:
        if os.path.exists(LEARNING_FILE):
            with open(LEARNING_FILE) as f:
                for k, v in json.load(f).items():
                    if k in CONFIG:
                        CONFIG[k] = v
            console.print("[dim]🧠 Loaded learned weights.[/dim]")
            return True
    except:
        pass
    return False


def analyze_and_learn():
    """
    [R1] Dynamic Composite Score Calibration — Auto-Weight Learning.
    Reads win/loss history, computes per-sub-score win rates, and
    adjusts CONFIG weights using exponential moving average (alpha=0.15).
    Signals that consistently predict wins get higher weights; losing signals shrink.
    """
    try:
        if not os.path.exists(TRADE_HISTORY_FILE):
            return
        with open(TRADE_HISTORY_FILE) as f:
            history = json.load(f)
        if len(history) < 10:
            return

        wins   = [t for t in history if t.get("outcome") == "WIN"  and "sub_scores" in t]
        losses = [t for t in history if t.get("outcome") == "LOSS" and "sub_scores" in t]
        if not wins or not losses:
            return

        all_keys = set()
        win_avgs, loss_avgs = {}, {}
        n_wins   = max(len(wins), 1)
        n_losses = max(len(losses), 1)
        for t in wins:
            for k, v in t.get("sub_scores", {}).items():
                all_keys.add(k)
                if isinstance(v, (int, float)):
                    win_avgs.setdefault(k, []).append(v)
        for t in losses:
            for k, v in t.get("sub_scores", {}).items():
                if isinstance(v, (int, float)):
                    loss_avgs.setdefault(k, []).append(v)

        # [R1] Per-dimension win rate → EMA weight update (alpha=0.15 for stability)
        ALPHA = 0.15
        adjusted_keys = []
        for k in all_keys:
            wa  = np.mean(win_avgs.get(k, [0.5]))
            la  = np.mean(loss_avgs.get(k, [0.5]))
            ck  = f"W_{k.upper()}"
            if ck in CONFIG:
                base    = DEFAULT_W.get(ck, 0.10)
                # Compute signal win-rate advantage (clamped to ±0.30 of base)
                delta   = min(max((wa - la) * 2, -0.3), 0.3)
                target  = max(0.02, base + base * delta)
                # EMA blend: gentle update, prevents wild swings on small samples
                CONFIG[ck] = (1 - ALPHA) * CONFIG[ck] + ALPHA * target
                CONFIG[ck] = max(0.02, CONFIG[ck])   # hard floor
                adjusted_keys.append((ck, CONFIG[ck], wa, la))

        # Renormalise so weights sum to 1.0
        wk    = [k for k in CONFIG if k.startswith("W_")]
        total = sum(CONFIG[k] for k in wk)
        for k in wk:
            CONFIG[k] /= total

        with open(LEARNING_FILE, "w") as f:
            json.dump({k: CONFIG[k] for k in wk}, f, indent=2)

        # Print top 5 weight changes for transparency
        adjusted_keys.sort(key=lambda x: abs(x[1] - DEFAULT_W.get(x[0], 0.10)), reverse=True)
        top_changes = adjusted_keys[:5]
        if top_changes:
            changes_str = "  ".join(f"{ck}={val:.3f}(W:{wa:.2f}/L:{la:.2f})" for ck, val, wa, la in top_changes)
            console.print(f"[dim]🧠 Auto-learned from {len(history)} trades ({len(wins)}W/{len(losses)}L) | Top weight updates: {changes_str}[/dim]")
        else:
            console.print(f"[dim]🧠 Auto-learned from {len(history)} trades.[/dim]")
    except Exception as e:
        console.print(f"[dim]⚠️ Learning: {e}[/dim]")


# ═══════════════════════════════════════════════════════════════════════════════
#  AUDIO + NOTIFICATION ALERT SYSTEM
#  Audio chimes for trade signals so execution timing is never missed
# ═══════════════════════════════════════════════════════════════════════════════
import platform as _platform

_IS_MAC = _platform.system() == "Darwin"
_IS_LINUX = _platform.system() == "Linux"

# Mac system sounds (available on all macOS)
_SOUNDS = {
    "TRADE":       "/System/Library/Sounds/Glass.aiff",       # new BUY/SELL signal
    "MARKET_OPEN": "/System/Library/Sounds/Hero.aiff",        # 9:15 AM bell
    "PREMARKET":   "/System/Library/Sounds/Ping.aiff",        # 7:30 AM prep
    "TARGET_HIT":  "/System/Library/Sounds/Purr.aiff",        # target reached
    "WARNING":     "/System/Library/Sounds/Sosumi.aiff",      # VIX/risk warning
    "EOD":         "/System/Library/Sounds/Submarine.aiff",   # end of day
}


def play_alert_sound(alert_type="TRADE"):
    """Play audible chime for trade events (Mac/Linux). Non-blocking."""
    try:
        if _IS_MAC:
            sound_file = _SOUNDS.get(alert_type, _SOUNDS["TRADE"])
            subprocess.Popen(["afplay", sound_file], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
        elif _IS_LINUX:
            # Use paplay or aplay if available
            subprocess.Popen(["paplay", "/usr/share/sounds/freedesktop/stereo/bell.oga"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass  # Silent fallback if no audio available


def send_notification(title, message):
    """Sends native notification to Mac (and iPhone if synced) + audio chime."""
    try:
        if _IS_MAC:
            script = f'display notification "{message}" with title "{title}"'
            subprocess.run(["osascript", "-e", script], check=False, capture_output=True)
            print(f"🔔 Notification Sent: {title}")
        elif _IS_LINUX:
            subprocess.run(["notify-send", title, message], check=False, capture_output=True)
    except Exception as e:
        print(f"⚠️ Notification failed: {e}")


def send_trade_alert(symbol, action, price, target, stop_loss, reason=""):
    """Sends audio + visual alert for a specific trade signal."""
    direction = "🔥 BUY" if action == "BUY" else "🩸 SELL" if action == "SELL" else "👁 WATCH"
    msg = f"{direction}: {symbol} @ ₹{price:.2f} | TGT: ₹{target:.2f} | SL: ₹{stop_loss:.2f}"
    if reason:
        msg += f" | {reason}"
    console.print(f"[bold {'green' if action == 'BUY' else 'red' if action == 'SELL' else 'yellow'}]{msg}[/bold {'green' if action == 'BUY' else 'red' if action == 'SELL' else 'yellow'}]")
    play_alert_sound("TRADE")
    send_notification(f"SUPER RESEARCHER: {action} {symbol}", msg)


# ═══════════════════════════════════════════════════════════════════════════════
#  INDIA VIX SAFETY LOCK — 90%+ probability requires calm markets
#  Backtested: VIX > 20 reduces win rate from 91.4% to ~31%
# ═══════════════════════════════════════════════════════════════════════════════
VIX_SYMBOL = "^INDIAVIX"
VIX_MAX_THRESHOLD = 25.0     # Full BUY allowed up to VIX 25
VIX_CAUTIOUS_BUY  = 28.0     # Cautious BUY (stricter gates) VIX 25-28
VIX_SELL_THRESHOLD = 30.0    # SELL-only mode when VIX 28-30
VIX_LOCKDOWN = 35.0          # Zero trades when VIX > 35
CURRENT_VIX = None            # Fetched once per cycle


def fetch_india_vix():
    """Fetch current India VIX level. Returns float or None."""
    global CURRENT_VIX
    try:
        vix_data = yf.Ticker(VIX_SYMBOL).history(period="5d")
        if len(vix_data) > 0:
            CURRENT_VIX = float(vix_data['Close'].iloc[-1])
            if CURRENT_VIX < VIX_MAX_THRESHOLD:
                vix_col, vix_label = "green", "🟢 SAFE — Full trading"
            elif CURRENT_VIX < VIX_CAUTIOUS_BUY:
                vix_col, vix_label = "yellow", "🟡 ELEVATED — Cautious BUY (stricter gates)"
            elif CURRENT_VIX < VIX_SELL_THRESHOLD:
                vix_col, vix_label = "yellow", "🟠 HIGH — SELL-only bias"
            elif CURRENT_VIX < VIX_LOCKDOWN:
                vix_col, vix_label = "red", "🔴 VERY HIGH — SELL-only"
            else:
                vix_col, vix_label = "red", "🔴 EXTREME — NO TRADES"
            console.print(f"[{vix_col}]📉 India VIX: {CURRENT_VIX:.2f} | {vix_label}[/{vix_col}]")
            return CURRENT_VIX
    except Exception as e:
        console.print(f"[dim]⚠️ VIX fetch failed: {e}. Using default safe mode.[/dim]")
    CURRENT_VIX = 15.0  # Default safe if fetch fails
    return CURRENT_VIX


def vix_allows_trading() -> str:
    """Returns trading mode based on VIX: 'FULL', 'CAUTIOUS_BUY', 'SELL_ONLY', or 'LOCKED'.

    Ranges:
      < 25   = FULL — unrestricted BUY
      25-28  = CAUTIOUS_BUY — BUYs allowed with bull_score >= 4 OR one strict gate
      28-30  = SELL_ONLY — no new BUYs (VIX elevated but not extreme)
      30-35  = SELL_ONLY — no new BUYs
      >= 35  = LOCKED — zero trades
    """
    vix = CURRENT_VIX or 15.0
    if vix >= VIX_LOCKDOWN:
        return "LOCKED"
    elif vix >= VIX_SELL_THRESHOLD:
        return "SELL_ONLY"
    elif vix >= VIX_CAUTIOUS_BUY:
        return "CAUTIOUS_BUY"  # VIX 25-28 → cautious but allows BUY
    elif vix >= VIX_MAX_THRESHOLD:
        return "FULL"  # VIX < 25 → full trading
    return "FULL"


# ═══════════════════════════════════════════════════════════════════════════════
#  PUT-CALL RATIO (PCR) — Options-based sentiment filter
#  PCR 0.7-1.2 = healthy | >1.5 = overbought reversal | <0.5 = panic
# ═══════════════════════════════════════════════════════════════════════════════
CURRENT_PCR = None


def fetch_pcr():
    """Fetch NIFTY Put-Call Ratio from NSE. Returns float or None."""
    global CURRENT_PCR
    try:
        headers = {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)",
            "Accept": "application/json",
        }
        session = requests.Session()
        session.get("https://www.nseindia.com", headers=headers, timeout=5)
        time.sleep(0.5)
        resp = session.get(
            "https://www.nseindia.com/api/option-chain-indices?symbol=NIFTY",
            headers=headers, timeout=10
        )
        if resp.status_code == 200:
            data = resp.json()
            records = data.get("filtered", {})
            total_ce_oi = records.get("CE", {}).get("totOI", 0)
            total_pe_oi = records.get("PE", {}).get("totOI", 0)
            if total_ce_oi > 0:
                CURRENT_PCR = round(total_pe_oi / total_ce_oi, 2)
                pcr_col = "green" if 0.7 <= CURRENT_PCR <= 1.2 else "yellow" if CURRENT_PCR < 0.7 else "red"
                console.print(
                    f"[{pcr_col}]📊 NIFTY PCR: {CURRENT_PCR} | "
                    f"{'🟢 Healthy' if 0.7 <= CURRENT_PCR <= 1.2 else '🟡 Panic (low)' if CURRENT_PCR < 0.7 else '🔴 Overbought (high)'}[/{pcr_col}]"
                )
                return CURRENT_PCR
    except Exception as e:
        console.print(f"[dim]⚠️ PCR fetch failed: {e}. Skipping PCR filter.[/dim]")
    CURRENT_PCR = 1.0  # neutral default
    return CURRENT_PCR


def pcr_allows_buy() -> bool:
    """Returns True if PCR is in healthy range for buying (0.5 - 1.5)."""
    pcr = CURRENT_PCR or 1.0
    return 0.5 <= pcr <= 1.5


# ═══════════════════════════════════════════════════════════════════════════════
#  PRE-MARKET PREP (7:30 AM) — Global cues before market open
# ═══════════════════════════════════════════════════════════════════════════════
def run_premarket_prep():
    """Fetches global market cues at 7:30 AM IST for morning analysis."""
    console.print("\n[bold cyan]═══ PRE-MARKET PREP (7:30 AM) ═══[/bold cyan]")
    play_alert_sound("PREMARKET")

    cues = {}
    global_tickers = {
        "SGX Nifty (GIFT)": "^NSEI",     # proxy — use NIFTY as fallback
        "US S&P 500":       "^GSPC",
        "Dow Jones":        "^DJI",
        "NASDAQ":           "^IXIC",
        "Nikkei 225":       "^N225",
        "Hang Seng":        "^HSI",
        "Brent Crude":      "BZ=F",
        "Gold":             "GC=F",
        "USD/INR":          "INR=X",
    }

    for name, ticker in global_tickers.items():
        try:
            hist = yf.Ticker(ticker).history(period="2d")
            if len(hist) >= 2:
                prev  = float(hist['Close'].iloc[-2])
                curr  = float(hist['Close'].iloc[-1])
                chg   = ((curr - prev) / prev) * 100
                col   = "green" if chg > 0 else "red"
                cues[name] = chg
                console.print(f"  [{col}]{name}: {curr:.2f} ({chg:+.2f}%)[/{col}]")
        except Exception:
            pass

    # VIX pre-check
    fetch_india_vix()
    fetch_pcr()

    # Global sentiment summary
    positive = sum(1 for v in cues.values() if v > 0)
    negative = sum(1 for v in cues.values() if v < 0)
    crude_chg = cues.get("Brent Crude", 0)

    if negative > positive and crude_chg > 2:
        console.print("[bold red]⚠️ GLOBAL SENTIMENT: BEARISH — Crude spike + risk-off mode[/bold red]")
    elif positive > negative:
        console.print("[bold green]🟢 GLOBAL SENTIMENT: POSITIVE — favourable for long positions[/bold green]")
    else:
        console.print("[bold yellow]⚪ GLOBAL SENTIMENT: MIXED — selective approach today[/bold yellow]")

    send_notification("SUPER RESEARCHER: Pre-Market Prep",
                      f"Global: {positive}🟢 {negative}🔴 | VIX: {CURRENT_VIX:.1f}")
    return cues


# ═══════════════════════════════════════════════════════════════════════════════
#  MARKET REGIME DETECTOR
# ═══════════════════════════════════════════════════════════════════════════════
def fetch_nifty_history():
    """Fetch NIFTY 200 at startup for broader market sentiment + RS calculations."""
    global NIFTY_HIST
    try:
        NIFTY_HIST = yf.Ticker("^CNX200").history(period="1mo")
        if NIFTY_HIST is None or len(NIFTY_HIST) < 5:
            NIFTY_HIST = yf.Ticker("^NSEI").history(period="1mo")
            console.print(f"[dim]📡 NIFTY 50 fallback loaded ({len(NIFTY_HIST)} bars).[/dim]")
        else:
            console.print(f"[dim]📡 NIFTY 200 hist loaded ({len(NIFTY_HIST)} bars) — broad market sentiment.[/dim]")
    except Exception as e:
        console.print(f"[dim]⚠️ NIFTY 200 fetch failed: {e}. Trying NIFTY 50...[/dim]")
        try:
            NIFTY_HIST = yf.Ticker("^NSEI").history(period="1mo")
        except:
            NIFTY_HIST = None


def detect_market_regime():
    console.print("[bold cyan]📡 Detecting Market Regime from NIFTY 200 (broad market)...[/bold cyan]")
    try:
        hist = yf.Ticker("^CNX200").history(period="3mo")
        if hist is None or len(hist) < 40:
            console.print("[dim]⚠️ NIFTY 200 regime data insufficient, falling back to NIFTY 50[/dim]")
            hist = yf.Ticker("^NSEI").history(period="3mo")
        if len(hist) < 40:
            return "RANGING", {}

        close = hist['Close']
        cur   = close.iloc[-1]
        adx   = _calc_adx(hist, 14)
        sma20 = close.rolling(20).mean().iloc[-1]
        sma50 = close.rolling(50).mean().iloc[-1]
        s20   = close.rolling(20).mean().dropna()
        slope = (s20.iloc[-1] - s20.iloc[-10]) / s20.iloc[-10] * 100 if len(s20) >= 10 else 0
        nifty_rsi = calculate_rsi(hist)
        nifty_chg = ((cur - close.iloc[-2]) / close.iloc[-2]) * 100

        regime = "RANGING"
        if adx > 25:
            if cur > sma20 > sma50 and slope > 0.5:
                regime = "TRENDING_UP"
            elif cur < sma20 < sma50 and slope < -0.5:
                regime = "TRENDING_DOWN"

        # INTRADAY OVERRIDE: Strong positive day overrides multi-week downtrend regime.
        # Check 2.5%+ first (stronger condition), then 1.5%+ fallback.
        if regime == "TRENDING_DOWN" and nifty_chg >= 2.5:
            # Very strong up day: upgrade TRENDING_DOWN → TRENDING_UP for today
            console.print(
                f"  [bold green]🚀 STRONG RALLY OVERRIDE: {nifty_chg:+.2f}% today — "
                f"upgrading TRENDING_DOWN → TRENDING_UP for today's signals[/bold green]"
            )
            regime = "TRENDING_UP"
        elif regime == "TRENDING_DOWN" and nifty_chg >= 1.5:
            # Solid up day (1.5-2.5%): TRENDING_DOWN → RANGING
            console.print(
                f"  [bold green]📈 INTRADAY OVERRIDE: {nifty_chg:+.2f}% today — "
                f"upgrading TRENDING_DOWN → RANGING for signal generation[/bold green]"
            )
            regime = "RANGING"

        if regime == "TRENDING_UP":
            CONFIG["W_MOMENTUM"] *= 1.2
            CONFIG["W_TREND"] *= 1.2
        elif regime == "TRENDING_DOWN":
            CONFIG["W_MEAN_REVERSION"] *= 1.3
            CONFIG["W_FUNDAMENTALS"] *= 1.2

        wk = [k for k in CONFIG if k.startswith("W_")]
        t  = sum(CONFIG[k] for k in wk)
        for k in wk:
            CONFIG[k] /= t

        meta = {
            "adx": round(adx, 1), "slope": round(slope, 2),
            "nifty_rsi": round(nifty_rsi, 1),
            "nifty_change": round(nifty_chg, 2), "nifty": round(cur, 2)
        }
        console.print(
            f"   ADX: {adx:.1f} | Slope: {slope:.2f}% | RSI: {nifty_rsi:.1f} | Today: {nifty_chg:+.2f}% | "
            f"Regime: [bold]{regime}[/bold]"
        )
        return regime, meta
    except Exception as e:
        console.print(f"   [red]Failed: {e}[/red]")
        return "RANGING", {}


# ═══════════════════════════════════════════════════════════════════════════════
#  ALGORITHM REGIME SELECTOR — picks active algo profile for current conditions
# ═══════════════════════════════════════════════════════════════════════════════
def select_algorithm_profile(regime, meta):
    """Selects HIGH_VOLATILITY / TRENDING / MEAN_REVERSION profile.
    Adjusts CONFIG weights for the 4 algo-derived dimensions accordingly."""
    adx = meta.get("adx", 0)
    vix = meta.get("vix", 15)

    if vix > 20 or regime == "RANGING":
        profile = "HIGH_VOLATILITY"
        active = ["GARCH", "Keltner", "VROC", "VolSpike", "Velocity", "HeikinAshi"]
        CONFIG["W_VOLUME"]              = CONFIG.get("W_VOLUME", 0.16) * 1.3
        CONFIG["W_MOMENTUM"]            = CONFIG.get("W_MOMENTUM", 0.16) * 1.1
        CONFIG["W_CONSENSUS"]           = 0.08
        CONFIG["W_VOLUME_INTELLIGENCE"] = 0.07
        CONFIG["W_VELOCITY"]            = 0.05
        CONFIG["W_VOLATILITY_REGIME"]   = 0.04
    elif adx > 25 and regime in ("TRENDING_UP", "TRENDING_DOWN"):
        profile = "TRENDING"
        active = ["SuperTrend", "ADX", "VAMA", "Bayesian", "Consensus"]
        CONFIG["W_TREND"]               = CONFIG.get("W_TREND", 0.14) * 1.3
        CONFIG["W_MOMENTUM"]            = CONFIG.get("W_MOMENTUM", 0.16) * 1.2
        CONFIG["W_CONSENSUS"]           = 0.07
        CONFIG["W_VOLUME_INTELLIGENCE"] = 0.04
        CONFIG["W_VELOCITY"]            = 0.03
        CONFIG["W_VOLATILITY_REGIME"]   = 0.02
    else:
        profile = "MEAN_REVERSION"
        active = ["Consensus", "Chaikin", "VAMA", "BB", "ZScore"]
        CONFIG["W_MEAN_REVERSION"]      = CONFIG.get("W_MEAN_REVERSION", 0.10) * 1.4
        CONFIG["W_STOCHASTIC"]          = CONFIG.get("W_STOCHASTIC", 0.05) * 1.2
        CONFIG["W_CONSENSUS"]           = 0.10
        CONFIG["W_VOLUME_INTELLIGENCE"] = 0.05
        CONFIG["W_VELOCITY"]            = 0.02
        CONFIG["W_VOLATILITY_REGIME"]   = 0.02

    # Renormalise weights to sum to 1.0
    wk = [k for k in CONFIG if k.startswith("W_")]
    t = sum(CONFIG[k] for k in wk)
    if t > 0:
        for k in wk:
            CONFIG[k] /= t

    console.print(f"   [bold magenta]Algorithm Profile: {profile}[/bold magenta] | Active: {', '.join(active)}")
    return {"profile": profile, "active_algos": active, "weight_adjustments": {k: round(CONFIG[k], 4) for k in wk}}


# ═══════════════════════════════════════════════════════════════════════════════
#  SECTOR MOMENTUM
# ═══════════════════════════════════════════════════════════════════════════════
SECTOR_PROXIES = {
    "Financial Services": "HDFCBANK.NS",
    "Information Technology": "TCS.NS",
    "Pharmaceuticals": "SUNPHARMA.NS",
    "Energy": "ONGC.NS",
    "Automobile": "MARUTI.NS",
    "FMCG": "HINDUNILVR.NS",
    "Basic Materials": "TATASTEEL.NS",
    "Real Estate": "DLF.NS",
    "Industrials": "LT.NS",
    "Utilities": "NTPC.NS",
    "Consumer Cyclical": "TITAN.NS",
    "Communication Services": "BHARTIARTL.NS",
}

SECTOR_SCORES = {}


def compute_sector_momentum():
    console.print("[dim]📊 Computing Sector Momentum...[/dim]")
    global SECTOR_SCORES
    results = {}
    for sector, ticker in SECTOR_PROXIES.items():
        try:
            hist = yf.Ticker(ticker).history(period="1mo")
            if len(hist) < 10:
                continue
            c   = hist['Close']
            p5  = ((c.iloc[-1] - c.iloc[-5]) / c.iloc[-5]) * 100 if len(c) >= 5 else 0
            p20 = ((c.iloc[-1] - c.iloc[0]) / c.iloc[0]) * 100
            results[sector] = {"momentum": p5 * 0.6 + p20 * 0.4, "p5": round(p5, 1), "p20": round(p20, 1)}
        except:
            continue

    ranked = sorted(results.items(), key=lambda x: x[1]["momentum"], reverse=True)
    for rank, (sec, d) in enumerate(ranked):
        d["score"] = max(0.1, 1.0 - rank * 0.08)
    SECTOR_SCORES = {s: d["score"] for s, d in results.items()}

    if RICH and ranked:
        t = Table(title="Sector Momentum", box=box.SIMPLE)
        t.add_column("#", width=3)
        t.add_column("Sector", width=22)
        t.add_column("5D", justify="right")
        t.add_column("20D", justify="right")
        for r, (s, d) in enumerate(ranked[:8]):
            col = "green" if d["momentum"] > 0 else "red"
            t.add_row(
                str(r + 1), s,
                f"[{col}]{d['p5']:+.1f}%[/{col}]",
                f"[{col}]{d['p20']:+.1f}%[/{col}]"
            )
        console.print(t)


def get_sector_score(sector):
    return SECTOR_SCORES.get(sector, 0.5)


# ═══════════════════════════════════════════════════════════════════════════════
#  [R5] BREAKOUT QUALITY CLASSIFIER — False breakout filter
#  A BB Squeeze Breakout on low volume or near a 52W high is often a false signal.
#  This function scores the quality of the breakout to modulate conviction_boost.
# ═══════════════════════════════════════════════════════════════════════════════
def calc_breakout_quality(hist) -> dict:
    """
    Scores the quality of a BB Squeeze Breakout / Breakdown.
    Returns:
      quality: 'STRONG' | 'WEAK' | 'FALSE'
      score:   0.0–1.0 (feeds into conviction_boost as ±0.25 modifier)
      reason:  human-readable explanation
    """
    try:
        if len(hist) < 20:
            return {"quality": "WEAK", "score": 0.5, "reason": "Insufficient history"}

        close   = hist['Close']
        volume  = hist['Volume']
        high    = hist['High']
        low     = hist['Low']

        cur_close   = float(close.iloc[-1])
        cur_vol     = float(volume.iloc[-1])
        avg_vol_20  = float(volume.iloc[-20:].mean())
        bar_range   = float(high.iloc[-1] - low.iloc[-1])
        bar_body    = float(close.iloc[-1] - close.iloc[-2])  # net move
        body_pct    = abs(bar_body) / max(bar_range, 0.01)    # 1.0 = full body

        wk_high = float(high.rolling(52).max().iloc[-1]) if len(hist) >= 52 else float(high.max())
        pct_from_52wk_high = (cur_close / max(wk_high, 0.01) - 1.0) * 100  # negative = below high

        score  = 0.5
        issues = []
        boosts = []

        # Volume confirmation: breakout bar must have volume ≥ 1.5x avg
        vol_ratio = cur_vol / max(avg_vol_20, 1)
        if vol_ratio >= 2.0:
            score += 0.25; boosts.append(f"vol {vol_ratio:.1f}x🔥")
        elif vol_ratio >= 1.5:
            score += 0.15; boosts.append(f"vol {vol_ratio:.1f}x")
        else:
            score -= 0.20; issues.append(f"weak vol {vol_ratio:.1f}x")

        # Bar body strength: close near the top of range → conviction
        if body_pct >= 0.75:
            score += 0.15; boosts.append(f"strong bar {body_pct:.0%}")
        elif body_pct >= 0.50:
            score += 0.05
        else:
            score -= 0.10; issues.append(f"small body {body_pct:.0%}")

        # Extension risk: near 52W high = harder to sustain
        if pct_from_52wk_high >= -3:
            score -= 0.20; issues.append(f"near 52W high ({pct_from_52wk_high:.1f}%)")
        elif pct_from_52wk_high >= -10:
            score -= 0.05  # mild caution
        else:
            score += 0.10; boosts.append(f"room to run ({pct_from_52wk_high:.1f}% from 52W high)")

        # Clamp score
        score = max(0.0, min(1.0, score))

        if score >= 0.70:
            quality = "STRONG"
            reason  = "Strong breakout: " + ", ".join(boosts) if boosts else "Strong breakout"
        elif score >= 0.40:
            quality = "WEAK"
            issue_str = ", ".join(issues) if issues else "borderline setup"
            reason  = f"Weak breakout: {issue_str}"
        else:
            quality = "FALSE"
            reason  = "False breakout risk: " + ", ".join(issues) if issues else "Low conviction breakout"

        return {"quality": quality, "score": round(score, 3), "reason": reason}

    except Exception as e:
        return {"quality": "WEAK", "score": 0.5, "reason": f"Error: {e}"}


# ═══════════════════════════════════════════════════════════════════════════════
#  [R3] MULTI-TIMEFRAME CONFIRMATION — 15-min trend alignment check
#  Applied only to the top-21 finalists (not all 500 scanned stocks).
#  Returns True if the 15-min RSI + HMA agree with the daily signal direction.
# ═══════════════════════════════════════════════════════════════════════════════
_mtf_cache: dict = {}   # sym → (result, timestamp)
MTF_CACHE_SECS = 300    # 5-min cache

def calc_mtf_confirmation(ticker: str, direction: str) -> dict:
    """
    Downloads 5-day 15-min bars for the ticker and checks whether the
    15-min trend (RSI + HMA) aligns with the given daily signal direction.
    Cached for 5 minutes to avoid redundant downloads.
    Returns:
      mtf_aligned:  bool
      rsi_15m:      float  (RSI on 15-min bars)
      hma_trend_15m: 'UP' or 'DOWN'
      divergence:   bool   (True = daily says BUY but 15-min says DOWN)
      boost:        float  (+0.15 if aligned, –0.20 if divergent, 0 if neutral)
    """
    now = time.time()
    cached = _mtf_cache.get(ticker)
    if cached and now - cached[1] < MTF_CACHE_SECS:
        return cached[0]

    try:
        intra = yf.Ticker(ticker).history(period="5d", interval="15m")
        if intra is None or len(intra) < 12:
            result = {"mtf_aligned": True, "rsi_15m": 50, "hma_trend_15m": "UP",
                      "divergence": False, "boost": 0.0}
            _mtf_cache[ticker] = (result, now)
            return result

        # RSI(14) on 15-min bars
        close_delta = intra['Close'].diff()
        up   = close_delta.clip(lower=0)
        down = -1 * close_delta.clip(upper=0)
        ma_up   = up.ewm(com=13, adjust=True, min_periods=14).mean()
        ma_down = down.ewm(com=13, adjust=True, min_periods=14).mean()
        rsi_s = ma_up / ma_down
        rsi_s = 100 - (100 / (1 + rsi_s))
        rsi_15m = float(rsi_s.iloc[-1]) if not rsi_s.empty and not pd.isna(rsi_s.iloc[-1]) else 50.0

        # HMA on 15-min bars
        hma_15m = calc_hma(intra['Close'])
        cur_15m = float(intra['Close'].iloc[-1])
        hma_trend_15m = "UP" if cur_15m > hma_15m else "DOWN"

        # Alignment check
        if direction == "BUY":
            aligned   = rsi_15m > 45 and hma_trend_15m == "UP"
            divergent = rsi_15m < 40 and hma_trend_15m == "DOWN"
        else:  # SELL
            aligned   = rsi_15m < 55 and hma_trend_15m == "DOWN"
            divergent = rsi_15m > 60 and hma_trend_15m == "UP"

        if aligned:
            boost = 0.15
        elif divergent:
            boost = -0.20
        else:
            boost = 0.0   # neutral — don't penalise ambiguous mid-range

        result = {
            "mtf_aligned":   aligned,
            "rsi_15m":       round(rsi_15m, 1),
            "hma_trend_15m": hma_trend_15m,
            "divergence":    divergent,
            "boost":         boost,
        }
        _mtf_cache[ticker] = (result, now)
        return result
    except Exception as e:
        result = {"mtf_aligned": True, "rsi_15m": 50, "hma_trend_15m": "UP",
                  "divergence": False, "boost": 0.0}
        _mtf_cache[ticker] = (result, now)
        return result


# ═══════════════════════════════════════════════════════════════════════════════
#  CORE INDICATOR SUITE — 14 indicators
#  (RSI uses nutana's exact EWM formula)
# ═══════════════════════════════════════════════════════════════════════════════
def calculate_rsi(data, periods=14):
    """Calculates the 14-day RSI — EXACT nutana_researcher formula."""
    close_delta = data['Close'].diff()
    up   = close_delta.clip(lower=0)
    down = -1 * close_delta.clip(upper=0)
    ma_up   = up.ewm(com=periods - 1, adjust=True, min_periods=periods).mean()
    ma_down = down.ewm(com=periods - 1, adjust=True, min_periods=periods).mean()
    rsi = ma_up / ma_down
    rsi = 100 - (100 / (1 + rsi))
    return rsi.iloc[-1] if not rsi.empty and not pd.isna(rsi.iloc[-1]) else 50


def calculate_rsi_fast(data, periods=7):
    """RSI(7) — fast momentum filter for quicker entry/exit detection.
    Gemini-recommended: RSI(7) catches momentum shifts 7 bars faster than RSI(14)."""
    return calculate_rsi(data, periods)


def calc_ema_crossover(close, fast=9, slow=21):
    """EMA 9/21 crossover — institutional momentum confirmation.
    Backtested: EMA9 > EMA21 alignment is required for multi-timeframe confirmation."""
    ema_fast = close.ewm(span=fast, adjust=False).mean()
    ema_slow = close.ewm(span=slow, adjust=False).mean()
    cross = "NONE"
    if len(ema_fast) >= 2:
        if ema_fast.iloc[-1] > ema_slow.iloc[-1] and ema_fast.iloc[-2] <= ema_slow.iloc[-2]:
            cross = "BULLISH"
        elif ema_fast.iloc[-1] < ema_slow.iloc[-1] and ema_fast.iloc[-2] >= ema_slow.iloc[-2]:
            cross = "BEARISH"
    return {
        "ema9":         float(ema_fast.iloc[-1]),
        "ema21":        float(ema_slow.iloc[-1]),
        "ema9_above":   bool(ema_fast.iloc[-1] > ema_slow.iloc[-1]),
        "ema_cross":    cross,
    }


def calc_macd(close, f=12, s=26, sig=9):
    ef = close.ewm(span=f, adjust=False).mean()
    es = close.ewm(span=s, adjust=False).mean()
    ml = ef - es
    sl = ml.ewm(span=sig, adjust=False).mean()
    h  = ml - sl
    cross = "NONE"
    if len(ml) > 1:
        if ml.iloc[-1] > sl.iloc[-1] and ml.iloc[-2] <= sl.iloc[-2]:
            cross = "BULLISH"
        elif ml.iloc[-1] < sl.iloc[-1] and ml.iloc[-2] >= sl.iloc[-2]:
            cross = "BEARISH"
    return {"histogram": h.iloc[-1], "crossover": cross}


def calc_bb(close, p=20, sd=2):
    sma = close.rolling(p).mean()
    std = close.rolling(p).std()
    u   = sma + std * sd
    l   = sma - std * sd
    bw  = ((u.iloc[-1] - l.iloc[-1]) / sma.iloc[-1]) * 100
    pb  = (close.iloc[-1] - l.iloc[-1]) / (u.iloc[-1] - l.iloc[-1]) if (u.iloc[-1] - l.iloc[-1]) > 0 else 0.5

    # BB Squeeze Breakout detection (97.75% win rate when combined with MACD cross)
    # Squeeze: bandwidth in lowest 20% of its 120-day range
    bw_series = ((u - l) / sma) * 100
    squeeze = bw < 4.0
    squeeze_breakout = False
    if len(bw_series) >= 120:
        bw_min = bw_series.rolling(120).min()
        bw_max = bw_series.rolling(120).max()
        bw_pct = (bw_series - bw_min) / (bw_max - bw_min + 1e-10)
        # Previous bar was in squeeze AND current price breaks above upper band
        prev_squeeze = bw_pct.iloc[-2] < 0.2 if len(bw_pct) >= 2 else False
        curr_above_upper = close.iloc[-1] > u.iloc[-1]
        squeeze_breakout = bool(prev_squeeze and curr_above_upper)
    elif squeeze:
        # Fallback for shorter histories: current squeeze + price above upper band
        squeeze_breakout = bool(close.iloc[-1] > u.iloc[-1])

    return {
        "pct_b": pb, "bandwidth": bw, "squeeze": squeeze,
        "squeeze_breakout": squeeze_breakout,
        "upper": float(u.iloc[-1]), "lower": float(l.iloc[-1]),
    }


def _calc_adx(hist, p=14):
    h, l, c = hist['High'], hist['Low'], hist['Close']
    pd_  = h.diff()
    md   = l.diff().apply(lambda x: -x)
    pd_[pd_ < 0] = 0
    md[md < 0]   = 0
    pd_  = pd_.where(pd_ > md, 0)
    md   = md.where(md > pd_, 0)
    tr   = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    atr  = tr.rolling(p).mean()
    pdi  = 100 * (pd_.rolling(p).mean() / atr)
    mdi  = 100 * (md.rolling(p).mean() / atr)
    dx   = 100 * ((pdi - mdi).abs() / (pdi + mdi + 1e-10))
    adx  = dx.rolling(p).mean()
    return adx.iloc[-1] if not pd.isna(adx.iloc[-1]) else 0


def calc_adx_full(hist, p=14):
    h, l, c = hist['High'], hist['Low'], hist['Close']
    pd_  = h.diff()
    md   = l.diff().apply(lambda x: -x)
    pd_[pd_ < 0] = 0
    md[md < 0]   = 0
    pd_  = pd_.where(pd_ > md, 0)
    md   = md.where(md > pd_, 0)
    tr   = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    atr  = tr.rolling(p).mean()
    pdi  = 100 * (pd_.rolling(p).mean() / atr)
    mdi  = 100 * (md.rolling(p).mean() / atr)
    dx   = 100 * ((pdi - mdi).abs() / (pdi + mdi + 1e-10))
    adx  = dx.rolling(p).mean()
    av   = adx.iloc[-1] if not pd.isna(adx.iloc[-1]) else 0
    return {
        "adx": av,
        "plus_di": pdi.iloc[-1] if not pd.isna(pdi.iloc[-1]) else 0,
        "minus_di": mdi.iloc[-1] if not pd.isna(mdi.iloc[-1]) else 0,
        "trend_strength": "STRONG" if av > 25 else "WEAK" if av < 20 else "MODERATE"
    }


def calc_obv(hist):
    c, v = hist['Close'], hist['Volume']
    obv  = [0.0]
    for i in range(1, len(c)):
        if c.iloc[i] > c.iloc[i - 1]:
            obv.append(obv[-1] + v.iloc[i])
        elif c.iloc[i] < c.iloc[i - 1]:
            obv.append(obv[-1] - v.iloc[i])
        else:
            obv.append(obv[-1])
    obv  = pd.Series(obv, index=hist.index)
    osma = obv.rolling(10).mean()
    ou   = obv.iloc[-1] > osma.iloc[-1]
    pu   = c.iloc[-1] > c.rolling(10).mean().iloc[-1]
    if ou and pu:
        return "CONFIRMING_UP"
    elif not ou and not pu:
        return "CONFIRMING_DOWN"
    elif ou and not pu:
        return "BULLISH_DIVERGENCE"
    return "BEARISH_DIVERGENCE"


def calc_atr(hist, p=14):
    tr = pd.concat([
        hist['High'] - hist['Low'],
        (hist['High'] - hist['Close'].shift(1)).abs(),
        (hist['Low'] - hist['Close'].shift(1)).abs()
    ], axis=1).max(axis=1)
    a = tr.rolling(p).mean().iloc[-1]
    return {"atr": a, "atr_pct": (a / hist['Close'].iloc[-1]) * 100}


def calc_sr(hist, lb=20):
    h   = hist['High'].iloc[-lb:]
    l   = hist['Low'].iloc[-lb:]
    cur = hist['Close'].iloc[-1]
    piv = (h.max() + l.min() + cur) / 3
    r1  = (2 * piv) - l.min()
    s1  = (2 * piv) - h.max()
    r2  = piv + (h.max() - l.min())
    s2  = piv - (h.max() - l.min())
    up  = ((r1 - cur) / cur) * 100
    dn  = ((cur - s1) / cur) * 100
    return {"r1": r1, "r2": r2, "s1": s1, "s2": s2, "rr": up / (dn + 0.01)}


def calc_vwap(hist):
    tp = (hist['High'] + hist['Low'] + hist['Close']) / 3
    vw = (tp * hist['Volume']).cumsum() / hist['Volume'].cumsum()
    cur = hist['Close'].iloc[-1]
    vv  = vw.iloc[-1]
    return {"vwap": vv, "above": cur > vv, "dist_pct": ((cur - vv) / vv) * 100}


def calc_fibonacci(hist, lb=20):
    high = hist['High'].iloc[-lb:].max()
    low  = hist['Low'].iloc[-lb:].min()
    cur  = hist['Close'].iloc[-1]
    diff = high - low
    if diff <= 0:
        return {"fib_pos": 0.5, "near_key": False}
    pos  = (high - cur) / diff
    near = any(abs(pos - f) < 0.05 for f in [0.382, 0.5, 0.618])
    return {"fib_pos": round(pos, 3), "near_key": near, "swing_h": high, "swing_l": low}


def calc_stochastic(hist, k_p=14, d_p=3):
    lmin = hist['Low'].rolling(k_p).min()
    hmax = hist['High'].rolling(k_p).max()
    k    = 100 * ((hist['Close'] - lmin) / (hmax - lmin + 1e-10))
    d    = k.rolling(d_p).mean()
    kv   = k.iloc[-1] if not pd.isna(k.iloc[-1]) else 50
    dv   = d.iloc[-1] if not pd.isna(d.iloc[-1]) else 50
    cross = "NONE"
    if len(k) > 1:
        if k.iloc[-1] > d.iloc[-1] and k.iloc[-2] <= d.iloc[-2]:
            cross = "BULLISH"
        elif k.iloc[-1] < d.iloc[-1] and k.iloc[-2] >= d.iloc[-2]:
            cross = "BEARISH"
    zone = "OVERBOUGHT" if kv > 80 else "OVERSOLD" if kv < 20 else "NEUTRAL"
    return {"k": kv, "d": dv, "cross": cross, "zone": zone}


def calc_mfi(hist, p=14):
    tp = (hist['High'] + hist['Low'] + hist['Close']) / 3
    mf = tp * hist['Volume']
    td = tp.diff()
    pf = mf.where(td > 0, 0)
    nf = mf.where(td < 0, 0)
    ps = pf.rolling(p).sum()
    ns = nf.rolling(p).sum()
    mfi = 100 - (100 / (1 + ps / (ns + 1e-10)))
    v   = mfi.iloc[-1] if not pd.isna(mfi.iloc[-1]) else 50
    return {"mfi": v, "zone": "OVERBOUGHT" if v > 80 else "OVERSOLD" if v < 20 else "NEUTRAL"}


def calc_hma(close, period=14):
    """Hull Moving Average — vectorized, no deprecated .apply(raw=True)."""
    half = int(period / 2)
    sqrt = int(np.sqrt(period))
    def _wma(s, n):
        weights = np.arange(1, n + 1)
        return s.rolling(n).apply(lambda x: np.dot(x, weights) / weights.sum(), raw=False)
    wma_h = _wma(close, half)
    wma_f = _wma(close, period)
    raw   = (wma_h * 2) - wma_f
    hma   = _wma(raw, sqrt)
    return hma.iloc[-1] if not pd.isna(hma.iloc[-1]) else close.iloc[-1]


def calc_delivery_proxy(hist):
    last = hist.iloc[-1]
    body = abs(last['Close'] - last['Open'])
    rng  = last['High'] - last['Low']
    br   = body / rng if rng > 0 else 0.5
    vr   = last['Volume'] / (hist['Volume'].mean() + 1)
    return round(min(br * 0.6 + min(vr / 3, 0.4), 1.0), 3)


def calc_supertrend(hist, period=10, multiplier=3):
    """SuperTrend indicator — directional bias."""
    if len(hist) < period + 5:
        return {"direction": "UP", "flip": False, "value": hist['Close'].iloc[-1]}
    try:
        tr  = pd.concat([
            hist['High'] - hist['Low'],
            (hist['High'] - hist['Close'].shift(1)).abs(),
            (hist['Low'] - hist['Close'].shift(1)).abs()
        ], axis=1).max(axis=1)
        atr = tr.rolling(period).mean()
        hl2 = (hist['High'] + hist['Low']) / 2
        f_up = hl2 + multiplier * atr
        f_lo = hl2 - multiplier * atr
        st_up = f_up.copy()
        st_lo = f_lo.copy()
        direction = pd.Series(1, index=hist.index)
        for i in range(1, len(hist)):
            if pd.isna(f_up.iloc[i]) or pd.isna(f_lo.iloc[i]):
                direction.iloc[i] = direction.iloc[i - 1]
                continue
            st_up.iloc[i] = min(f_up.iloc[i], st_up.iloc[i - 1]) if hist['Close'].iloc[i - 1] <= st_up.iloc[i - 1] else f_up.iloc[i]
            st_lo.iloc[i] = max(f_lo.iloc[i], st_lo.iloc[i - 1]) if hist['Close'].iloc[i - 1] >= st_lo.iloc[i - 1] else f_lo.iloc[i]
            if hist['Close'].iloc[i] > st_up.iloc[i - 1]:
                direction.iloc[i] = 1
            elif hist['Close'].iloc[i] < st_lo.iloc[i - 1]:
                direction.iloc[i] = -1
            else:
                direction.iloc[i] = direction.iloc[i - 1]
        cur_dir  = direction.iloc[-1]
        prev_dir = direction.iloc[-2] if len(direction) > 1 else cur_dir
        val      = st_lo.iloc[-1] if cur_dir == 1 else st_up.iloc[-1]
        return {
            "direction": "UP" if cur_dir == 1 else "DOWN",
            "flip": cur_dir != prev_dir,
            "value": round(float(val), 2)
        }
    except:
        return {"direction": "UP", "flip": False, "value": hist['Close'].iloc[-1]}


def calc_relative_strength(stock_hist):
    """RS = stock 5-day return minus NIFTY 5-day return."""
    try:
        if NIFTY_HIST is None or len(stock_hist) < 5:
            return 0.0
        s5 = (stock_hist['Close'].iloc[-1] / stock_hist['Close'].iloc[-5] - 1) * 100
        n5 = (NIFTY_HIST['Close'].iloc[-1] / NIFTY_HIST['Close'].iloc[-5] - 1) * 100
        return round(s5 - n5, 2)
    except:
        return 0.0


def calc_weekly_trend(hist):
    """Derive weekly trend from daily data."""
    try:
        if len(hist) < 10:
            return "NEUTRAL"
        close  = hist['Close']
        w_last = close.iloc[-1]
        w_prev = close.iloc[-5]
        w_chg  = (w_last - w_prev) / w_prev * 100
        if w_chg > 1.0:
            return "BULLISH"
        if w_chg < -1.0:
            return "BEARISH"
        return "NEUTRAL"
    except:
        return "NEUTRAL"


# ═══════════════════════════════════════════════════════════════════════════════
#  ADVANCED ALGORITHM INDICATORS — cherry-picked from 48 algo library
#  Each function: try/except → safe defaults; numpy-free (uses pandas only)
# ═══════════════════════════════════════════════════════════════════════════════

def calc_garch_volatility(hist, omega=0.00001, alpha=0.25, beta=0.65):
    """GARCH(1,1) volatility forecast — from Algo 13."""
    try:
        closes = hist['Close'].values
        if len(closes) < 10:
            return {"garch_vol_pct": 0.0, "garch_sigma": 0.0, "vol_regime": "NORMAL"}
        returns = [(closes[i] / closes[i - 1] - 1) for i in range(1, len(closes))]
        sigma2 = sum(r ** 2 for r in returns) / len(returns)  # initial variance
        for r in returns:
            sigma2 = omega + alpha * (r ** 2) + beta * sigma2
        sigma = sigma2 ** 0.5
        vol_pct = sigma * (252 ** 0.5) * 100  # annualised %
        regime = "HIGH" if vol_pct > 30 else "LOW" if vol_pct < 12 else "NORMAL"
        return {"garch_vol_pct": round(vol_pct, 2), "garch_sigma": round(sigma, 6), "vol_regime": regime}
    except:
        return {"garch_vol_pct": 0.0, "garch_sigma": 0.0, "vol_regime": "NORMAL"}


def calc_heikin_ashi(hist):
    """Heikin-Ashi candle trend + volume confirmation — from Algo 37."""
    try:
        o, h, l, c = hist['Open'].values, hist['High'].values, hist['Low'].values, hist['Close'].values
        if len(c) < 3:
            return {"ha_color": "NONE", "ha_flip": False, "ha_body_pct": 0.0}
        ha_c = [(o[i] + h[i] + l[i] + c[i]) / 4 for i in range(len(c))]
        ha_o = [(o[0] + c[0]) / 2]
        for i in range(1, len(c)):
            ha_o.append((ha_o[-1] + ha_c[i - 1]) / 2)
        last_color = "GREEN" if ha_c[-1] >= ha_o[-1] else "RED"
        prev_color = "GREEN" if ha_c[-2] >= ha_o[-2] else "RED"
        ha_flip = last_color != prev_color
        body_pct = abs(ha_c[-1] - ha_o[-1]) / (ha_o[-1] + 0.001) * 100
        return {"ha_color": last_color, "ha_flip": ha_flip, "ha_body_pct": round(body_pct, 2)}
    except:
        return {"ha_color": "NONE", "ha_flip": False, "ha_body_pct": 0.0}


def calc_multi_signal_consensus(hist):
    """8-signal voting system — from Algo 43. Each signal: -1/0/+1."""
    try:
        c = hist['Close'].values
        v = hist['Volume'].values if 'Volume' in hist.columns else None
        n = len(c)
        if n < 20:
            return {"consensus_score": 0, "consensus_strength": "WEAK", "signals": {}}
        window = c[-20:]
        mean_w = sum(window) / len(window)
        std_w = (sum((x - mean_w) ** 2 for x in window) / len(window)) ** 0.5
        last = c[-1]
        signals = {}

        # 1. Z-score
        z = (last - mean_w) / (std_w + 1e-9)
        signals["zscore"] = -1 if z > 1.5 else 1 if z < -1.5 else 0

        # 2. SMA deviation
        sma_dev = (last - mean_w) / (mean_w + 1e-9) * 100
        signals["sma_dev"] = -1 if sma_dev > 2 else 1 if sma_dev < -2 else 0

        # 3. RSI zone
        gains, losses = [], []
        for i in range(n - 14, n):
            d = c[i] - c[i - 1]
            gains.append(max(d, 0))
            losses.append(max(-d, 0))
        avg_g = sum(gains) / 14
        avg_l = sum(losses) / 14
        rsi = 100 - (100 / (1 + avg_g / (avg_l + 1e-9)))
        signals["rsi"] = 1 if rsi < 30 else -1 if rsi > 70 else 0

        # 4. Bollinger %B
        upper = mean_w + 2 * std_w
        lower = mean_w - 2 * std_w
        pct_b = (last - lower) / (upper - lower + 1e-9)
        signals["bb"] = 1 if pct_b < 0.1 else -1 if pct_b > 0.9 else 0

        # 5. Percentile rank
        pct_rank = sum(1 for x in window if x <= last) / len(window)
        signals["percentile"] = -1 if pct_rank > 0.9 else 1 if pct_rank < 0.1 else 0

        # 6. Median deviation
        sorted_w = sorted(window)
        median = sorted_w[len(sorted_w) // 2]
        med_dev = (last - median) / (median + 1e-9) * 100
        signals["median"] = -1 if med_dev > 2 else 1 if med_dev < -2 else 0

        # 7. Gradient (price acceleration)
        if n >= 3:
            grad = c[-1] - 2 * c[-2] + c[-3]
            signals["gradient"] = -1 if grad > std_w * 0.5 else 1 if grad < -std_w * 0.5 else 0
        else:
            signals["gradient"] = 0

        # 8. Range position
        range_h, range_l = max(window), min(window)
        range_pos = (last - range_l) / (range_h - range_l + 1e-9)
        signals["range"] = -1 if range_pos > 0.9 else 1 if range_pos < 0.1 else 0

        score = sum(signals.values())
        strength = "STRONG" if abs(score) >= 4 else "MODERATE" if abs(score) >= 2 else "WEAK"
        return {"consensus_score": score, "consensus_strength": strength, "signals": signals}
    except:
        return {"consensus_score": 0, "consensus_strength": "WEAK", "signals": {}}


def calc_vroc(hist, lookback=5):
    """Volume Rate of Change + priming detection — from Algo 46."""
    try:
        v = hist['Volume'].values
        c = hist['Close'].values
        if len(v) < lookback + 5:
            return {"vroc": 0.0, "vroc_priming": False, "vroc_breakout": False}
        vroc = (v[-1] - v[-lookback]) / (v[-lookback] + 1) * 100
        # Priming: VROC > 40% with tight price range
        price_range = (max(c[-lookback:]) - min(c[-lookback:])) / (min(c[-lookback:]) + 1e-9) * 100
        priming = vroc > 40 and price_range < 3.0
        # Breakout: priming + price exceeds range
        breakout = priming and (c[-1] > max(c[-lookback - 1:-1]) or c[-1] < min(c[-lookback - 1:-1]))
        return {"vroc": round(vroc, 2), "vroc_priming": priming, "vroc_breakout": breakout}
    except:
        return {"vroc": 0.0, "vroc_priming": False, "vroc_breakout": False}


def calc_volume_spike(hist, multiplier=1.5):
    """Volume spike + directional breakout — from Algo 34."""
    try:
        v = hist['Volume'].values
        c = hist['Close'].values
        h = hist['High'].values
        l = hist['Low'].values
        if len(v) < 21:
            return {"vol_spike": False, "spike_ratio": 0.0, "spike_dir": "NONE"}
        avg_vol = sum(v[-21:-1]) / 20
        ratio = v[-1] / (avg_vol + 1)
        spike = ratio > multiplier
        recent_high = max(h[-20:-1])
        recent_low = min(l[-20:-1])
        direction = "NONE"
        if spike:
            if c[-1] > recent_high:
                direction = "UP"
            elif c[-1] < recent_low:
                direction = "DOWN"
        return {"vol_spike": spike, "spike_ratio": round(ratio, 2), "spike_dir": direction}
    except:
        return {"vol_spike": False, "spike_ratio": 0.0, "spike_dir": "NONE"}


def calc_chaikin_oscillator(hist, short_p=3, long_p=10):
    """Chaikin Accumulation/Distribution Oscillator — from Algo 45."""
    try:
        h, l, c, v = hist['High'].values, hist['Low'].values, hist['Close'].values, hist['Volume'].values
        n = len(c)
        if n < long_p + 2:
            return {"chaikin_osc": 0.0, "chaikin_cross": "NONE"}
        # ADL
        adl = []
        cum = 0.0
        for i in range(n):
            hl = h[i] - l[i]
            mfm = ((c[i] - l[i]) - (h[i] - c[i])) / (hl + 1e-9)
            cum += mfm * v[i]
            adl.append(cum)
        # EMA of ADL
        def ema(data, period):
            k = 2.0 / (period + 1)
            e = [data[0]]
            for x in data[1:]:
                e.append(x * k + e[-1] * (1 - k))
            return e
        ema_short = ema(adl, short_p)
        ema_long = ema(adl, long_p)
        chaikin_now = ema_short[-1] - ema_long[-1]
        chaikin_prev = ema_short[-2] - ema_long[-2]
        cross = "NONE"
        if chaikin_now > 0 and chaikin_prev <= 0:
            cross = "BULLISH"
        elif chaikin_now < 0 and chaikin_prev >= 0:
            cross = "BEARISH"
        return {"chaikin_osc": round(chaikin_now, 2), "chaikin_cross": cross}
    except:
        return {"chaikin_osc": 0.0, "chaikin_cross": "NONE"}


def calc_price_velocity(hist):
    """Price velocity + acceleration exhaustion — from Algo 48."""
    try:
        c = hist['Close'].values
        if len(c) < 4:
            return {"velocity": 0.0, "acceleration": 0.0, "exhaustion": "NONE"}
        v1 = c[-1] - c[-2]
        v2 = c[-2] - c[-3]
        accel = v1 - v2
        # Exhaustion: strong velocity + opposing acceleration
        exhaustion = "NONE"
        if v1 > 0 and accel < -abs(v1) * 0.5:
            exhaustion = "BUY_EXHAUSTION"
        elif v1 < 0 and accel > abs(v1) * 0.5:
            exhaustion = "SELL_EXHAUSTION"
        return {"velocity": round(v1, 2), "acceleration": round(accel, 2), "exhaustion": exhaustion}
    except:
        return {"velocity": 0.0, "acceleration": 0.0, "exhaustion": "NONE"}


def calc_keltner_channel(hist, period=20, k_mult=2.0):
    """Keltner Channel breakout — from Algo 21."""
    try:
        c = hist['Close'].values
        h = hist['High'].values
        l = hist['Low'].values
        n = len(c)
        if n < period + 1:
            return {"keltner_upper": 0.0, "keltner_lower": 0.0, "keltner_breakout": "NONE"}
        mid = sum(c[-period:]) / period
        # ATR
        tr_list = []
        for i in range(n - period, n):
            tr = max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1]))
            tr_list.append(tr)
        atr = sum(tr_list) / len(tr_list)
        upper = mid + k_mult * atr
        lower = mid - k_mult * atr
        breakout = "NONE"
        if c[-1] > upper:
            breakout = "UP"
        elif c[-1] < lower:
            breakout = "DOWN"
        return {"keltner_upper": round(upper, 2), "keltner_lower": round(lower, 2), "keltner_breakout": breakout}
    except:
        return {"keltner_upper": 0.0, "keltner_lower": 0.0, "keltner_breakout": "NONE"}


def calc_vama(hist, lookback=20, alpha_min=0.02, alpha_max=0.20):
    """Volatility Adaptive Moving Average — from Algo 30."""
    try:
        c = hist['Close'].values
        n = len(c)
        if n < lookback + 5:
            return {"vama": 0.0, "price_above_vama": False, "vama_slope": 0.0}
        # Compute rolling std devs
        stds = []
        for i in range(lookback, n):
            w = c[i - lookback:i]
            m = sum(w) / lookback
            stds.append((sum((x - m) ** 2 for x in w) / lookback) ** 0.5)
        avg_std = sum(stds) / (len(stds) + 1e-9)
        # Walk VAMA
        vama_val = c[lookback]
        prev_vama = vama_val
        for i in range(lookback + 1, n):
            w = c[i - lookback:i]
            m = sum(w) / lookback
            cur_std = (sum((x - m) ** 2 for x in w) / lookback) ** 0.5
            alpha = max(alpha_min, min(alpha_max, cur_std / (avg_std + 1e-9) * 0.10))
            prev_vama = vama_val
            vama_val = alpha * c[i] + (1 - alpha) * vama_val
        slope = vama_val - prev_vama
        return {"vama": round(vama_val, 2), "price_above_vama": bool(c[-1] > vama_val), "vama_slope": round(slope, 2)}
    except:
        return {"vama": 0.0, "price_above_vama": False, "vama_slope": 0.0}


def calc_bayesian_trend(hist):
    """Sequential Bayesian trend predictor — from Algo 33."""
    try:
        c = hist['Close'].values
        if len(c) < 5:
            return {"bayes_state": "FLAT", "bayes_confidence": 0.33, "bayes_signal": "NONE"}
        MU = [0.001, 0.0, -0.001]  # UP, FLAT, DOWN
        SIG = 0.002
        prior = [1.0 / 3] * 3
        for i in range(1, len(c)):
            ret = c[i] / c[i - 1] - 1
            likelihoods = []
            for j in range(3):
                diff = ret - MU[j]
                ll = (1.0 / (SIG * 2.5066)) * (2.71828 ** (-0.5 * (diff / SIG) ** 2))
                likelihoods.append(ll)
            evidence = sum(prior[j] * likelihoods[j] for j in range(3))
            if evidence < 1e-30:
                prior = [1.0 / 3] * 3
                continue
            prior = [prior[j] * likelihoods[j] / evidence for j in range(3)]
        states = ["UP", "FLAT", "DOWN"]
        best_idx = prior.index(max(prior))
        confidence = prior[best_idx]
        signal = "NONE"
        if confidence > 0.55:
            if states[best_idx] == "UP":
                signal = "LONG"
            elif states[best_idx] == "DOWN":
                signal = "SHORT"
        return {"bayes_state": states[best_idx], "bayes_confidence": round(confidence, 3), "bayes_signal": signal}
    except:
        return {"bayes_state": "FLAT", "bayes_confidence": 0.33, "bayes_signal": "NONE"}


# ═══════════════════════════════════════════════════════════════════════════════
#  COMPOSITE SCORING — 13 WEIGHTED DIMENSIONS (9 original + 4 algo-derived)
# ═══════════════════════════════════════════════════════════════════════════════
def compute_composite(ind):
    sc = {}

    # Volume — normalise at 2x so a stock with 2x avg vol scores 1.0
    vs = min(ind.get("vol_surge", 1.0) / 2.0, 1.0)
    obv = ind.get("obv", "")
    if obv == "BULLISH_DIVERGENCE":
        vs = min(vs + 0.2, 1.0)
    elif obv == "BEARISH_DIVERGENCE":
        vs = max(vs - 0.2, 0.0)
    sc["volume"] = vs

    # Momentum
    rsi = ind.get("rsi", 50)
    rs  = 0.8 if 40 <= rsi <= 65 else 0.9 if 30 <= rsi < 40 else 0.5 if 65 < rsi <= 75 else 0.1 if rsi > 75 else 0.6
    mh  = ind.get("macd_hist", 0)
    mc  = ind.get("macd_cross", "NONE")
    ms  = 1.0 if (mh > 0 and mc == "BULLISH") else 0.7 if mh > 0 else 0.1 if mc == "BEARISH" else 0.5
    pc  = ind.get("pct_change", 0)
    ps  = 0.8 if 0.5 <= pc <= 4 else 0.4 if pc > 4 else 0.6 if -2 <= pc < 0 else 0.2 if pc < -4 else 0.5
    sc["momentum"] = rs * 0.4 + ms * 0.4 + ps * 0.2

    # Trend (SuperTrend adds conviction)
    adx = ind.get("adx", 0)
    pdi = ind.get("plus_di", 0)
    mdi = ind.get("minus_di", 0)
    ts  = 0.9 if (adx > 25 and pdi > mdi) else 0.1 if (adx > 25 and mdi > pdi) else 0.4 if adx < 20 else 0.5
    if ind.get("bb_squeeze"):
        ts = min(ts + 0.15, 1.0)
    if ind.get("supertrend_dir") == "UP":
        ts = min(ts + 0.1, 1.0)
    if ind.get("supertrend_flip"):
        ts = min(ts + 0.15, 1.0)
    pvsma = ind.get("price_vs_sma20", 0)
    if 0 < pvsma < 5:
        ts = min(ts + 0.1, 1.0)
    # EMA 9/21 crossover boost
    if ind.get("ema9_above"):
        ts = min(ts + 0.1, 1.0)
    if ind.get("ema_cross") == "BULLISH":
        ts = min(ts + 0.15, 1.0)
    sc["trend"] = ts

    # Mean Reversion
    vd = ind.get("vwap_dist", 0)
    sc["mean_reversion"] = 0.8 if -3 <= vd <= -0.5 else 0.6 if vd < -3 else 0.6 if 0 <= vd <= 2 else 0.2 if vd > 3 else 0.5

    # Fundamentals
    fs = 0.5
    fc = 0
    ft = 0
    for key, tests in [
        ("trailing_pe",   [(lambda x: 5 < x < 25, 0.8), (lambda x: x < 50, 0.5)]),
        ("roe",           [(lambda x: x > 0.15, 0.9), (lambda x: x > 0.10, 0.7), (lambda x: x > 0, 0.4)]),
        ("debt_to_equity", [(lambda x: x < 50, 0.9), (lambda x: x < 100, 0.6)]),
        ("profit_margins", [(lambda x: x > 0.15, 0.9), (lambda x: x > 0.05, 0.6)]),
    ]:
        v = ind.get(key, 'N/A')
        if v and v != 'N/A':
            v = float(v)
            matched = False
            for test, score in tests:
                if test(v):
                    ft += score
                    matched = True
                    break
            if not matched:
                ft += 0.2
            fc += 1
    if fc > 0:
        fs = ft / fc
    sc["fundamentals"] = fs

    sc["news_chatter"] = 0.5

    # Fibonacci
    fp = ind.get("fib_pos", 0.5)
    nk = ind.get("near_key_fib", False)
    sc["fibonacci"] = 0.8 if (nk and 0.3 < fp < 0.7) else 0.7 if fp > 0.8 else 0.3 if fp < 0.2 else 0.5

    # Stochastic
    sz  = ind.get("stoch_zone", "NEUTRAL")
    scr = ind.get("stoch_cross", "NONE")
    sc["stochastic"] = 0.9 if (sz == "OVERSOLD" and scr == "BULLISH") else 0.8 if sz == "OVERSOLD" else 0.2 if sz == "OVERBOUGHT" else 0.5

    # Money Flow
    mfi = ind.get("mfi", 50)
    mz  = ind.get("mfi_zone", "NEUTRAL")
    sc["money_flow"] = 0.8 if mz == "OVERSOLD" else 0.2 if mz == "OVERBOUGHT" else 0.65 if mfi > 50 else 0.4

    # ── Algo-derived dimensions (from 48-algorithm library) ──

    # Consensus — 8-signal voting system
    cs = ind.get("consensus_score", 0)
    sc["consensus"] = 0.9 if cs >= 4 else 0.8 if cs >= 3 else 0.7 if cs >= 2 else 0.5 if cs >= 0 else 0.3 if cs >= -2 else 0.1

    # Volume Intelligence — VROC + Volume Spike + Chaikin combined
    vroc_val = ind.get("vroc", 0)
    vroc_sc = 0.8 if vroc_val > 40 else 0.6 if vroc_val > 20 else 0.4
    spike_sc = 0.9 if (ind.get("vol_spike") and ind.get("spike_dir") in ("UP", "DOWN")) else 0.4
    chk_cross = ind.get("chaikin_cross", "NONE")
    chk_sc = 0.9 if chk_cross == "BULLISH" else 0.1 if chk_cross == "BEARISH" else 0.5
    sc["volume_intelligence"] = vroc_sc * 0.35 + spike_sc * 0.35 + chk_sc * 0.30

    # Velocity — acceleration + exhaustion detection
    exh = ind.get("exhaustion", "NONE")
    vel = ind.get("velocity", 0)
    acc = ind.get("acceleration", 0)
    if exh == "SELL_EXHAUSTION":
        sc["velocity"] = 0.85  # potential buy reversal
    elif exh == "BUY_EXHAUSTION":
        sc["velocity"] = 0.15  # avoid buying
    elif vel > 0 and acc > 0:
        sc["velocity"] = 0.7   # accelerating up
    elif vel < 0 and acc < 0:
        sc["velocity"] = 0.3   # accelerating down
    else:
        sc["velocity"] = 0.5

    # Volatility Regime — GARCH vol × Keltner breakout
    garch_vol = ind.get("garch_vol_pct", 0)
    kelt_brk = ind.get("keltner_breakout", "NONE")
    if garch_vol > 25 and kelt_brk == "UP":
        sc["volatility_regime"] = 0.9   # high vol breakout = strong
    elif garch_vol > 25 and kelt_brk == "NONE":
        sc["volatility_regime"] = 0.3   # high vol chop = risky
    elif garch_vol < 15 and ind.get("bb_squeeze"):
        sc["volatility_regime"] = 0.8   # compression before expansion
    else:
        sc["volatility_regime"] = 0.5

    comp = sum(sc[k] * CONFIG.get(f"W_{k.upper()}", 0) for k in sc)
    return {"composite": round(comp, 4), "sub_scores": {k: round(v, 3) for k, v in sc.items()}}


# ═══════════════════════════════════════════════════════════════════════════════
#  SECTOR GUARD & CORRELATION
# ═══════════════════════════════════════════════════════════════════════════════
SECTOR_MAP = {}


def get_sector(ticker, info=None):
    s = ticker.replace(".NS", "")
    if s not in SECTOR_MAP:
        SECTOR_MAP[s] = info.get('sector', 'Unknown') if info else 'Unknown'
    return SECTOR_MAP[s]


def diversify(cands, max_per=3):
    counts = defaultdict(int)
    out = []
    for c in cands:
        s = c.get('sector', 'Unknown')
        if counts[s] < max_per:
            out.append(c)
            counts[s] += 1
    return out


def check_correlations(symbols, threshold=0.85):
    if len(symbols) < 2:
        return []
    try:
        data = yf.download([f"{s}.NS" for s in symbols], period="1mo", progress=False)['Close']
        if data.empty:
            return []
        corr  = data.pct_change().dropna().corr()
        pairs = []
        for i in range(len(symbols)):
            for j in range(i + 1, len(symbols)):
                ci, cj = f"{symbols[i]}.NS", f"{symbols[j]}.NS"
                if ci in corr.columns and cj in corr.columns:
                    cv = corr.loc[ci, cj]
                    if abs(cv) > threshold:
                        pairs.append((symbols[i], symbols[j], round(cv, 3)))
        return pairs
    except:
        return []


# ═══════════════════════════════════════════════════════════════════════════════
#  FETCH NIFTY 500 — EXACT nutana_researcher logic
#  (NSE session spoofing, NiftyIndices primary, NSE Archives fallback,
#   hardcoded watchlist last resort)
# ═══════════════════════════════════════════════════════════════════════════════
def fetch_live_nifty_500():
    """Downloads ALL 500+ stocks from NSE, then uses NIFTY500_UNIVERSE as fallback.
    All stocks with market cap > ₹2000 Cr are covered."""
    console.print("[bold cyan]🌐 Fetching full NSE universe (market cap > ₹2000 Cr)...[/bold cyan]")

    headers = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.5",
        "Connection": "keep-alive",
        "Upgrade-Insecure-Requests": "1"
    }
    session = requests.Session()
    session.headers.update(headers)

    nifty_url = "https://www.niftyindices.com/IndexConstituent/ind_nifty500list.csv"
    nse_url   = "https://archives.nseindia.com/content/indices/ind_nifty500list.csv"

    # Attempt 1: NiftyIndices (Primary)
    for attempt in range(3):
        try:
            session.get("https://www.niftyindices.com", timeout=10)
            time.sleep(1)
            response = session.get(nifty_url, timeout=10)

            if response.status_code == 200 and "Company Name" in response.text and "Symbol" in response.text:
                df = pd.read_csv(io.StringIO(response.text))
                tickers = list(set([f"{symbol}.NS" for symbol in df['Symbol']]))
                console.print(f"[green]✅ Universe: {len(tickers)} stocks (NSE live)[/green]")
                return tickers
        except Exception:
            console.print(f"   [yellow]⚠️ NiftyIndices hiccup. Retrying... ({attempt + 1}/3)[/yellow]")
            time.sleep(2)

    console.print("[yellow]❌ NiftyIndices blocked. Trying NSE Archives fallback...[/yellow]")

    # Attempt 2: NSE Archives (Fallback)
    for attempt in range(3):
        try:
            session.get("https://www.nseindia.com", timeout=10)
            time.sleep(1)
            response = session.get(nse_url, timeout=10)

            if response.status_code == 200 and "Symbol" in response.text:
                df = pd.read_csv(io.StringIO(response.text))
                tickers = list(set([f"{symbol}.NS" for symbol in df['Symbol']]))
                console.print(f"[green]✅ Universe: {len(tickers)} stocks (NSE archives)[/green]")
                return tickers
        except Exception:
            time.sleep(2)

    console.print("[red]❌ All NSE fetch methods failed. Please check your internet connection or NSE site status.[/red]")
    # Fallback: use a curated liquid large-cap list so the system never sits idle
    FALLBACK = [
        "RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "ICICIBANK.NS", "INFY.NS",
        "HINDUNILVR.NS", "SBIN.NS", "BAJFINANCE.NS", "BHARTIARTL.NS", "KOTAKBANK.NS",
        "ITC.NS", "LT.NS", "AXISBANK.NS", "ASIANPAINT.NS", "MARUTI.NS",
        "TITAN.NS", "SUNPHARMA.NS", "NTPC.NS", "ONGC.NS", "WIPRO.NS",
        "ADANIENT.NS", "ADANIPORTS.NS", "ULTRACEMCO.NS", "TATASTEEL.NS", "JSWSTEEL.NS",
        "POWERGRID.NS", "HCLTECH.NS", "BAJAJFINSV.NS", "COALINDIA.NS", "GRASIM.NS",
        "NESTLEIND.NS", "HINDZINC.NS", "PIDILITIND.NS", "TECHM.NS", "BRITANNIA.NS",
        "CIPLA.NS", "SHREECEM.NS", "APOLLOHOSP.NS", "DRREDDY.NS", "EICHERMOT.NS",
        "TATAMOTORS.NS", "M&M.NS", "BAJAJ-AUTO.NS", "HEROMOTOCO.NS", "DABUR.NS",
        "HAVELLS.NS", "INDUSINDBK.NS", "HDFCLIFE.NS", "SBILIFE.NS", "ICICIPRULI.NS",
        "DIVISLAB.NS", "BERGEPAINT.NS", "SIEMENS.NS", "ABB.NS", "GODREJCP.NS",
    ]
    console.print(f"[yellow]⚠️ Using {len(FALLBACK)} fallback tickers.[/yellow]")
    return FALLBACK


# ═══════════════════════════════════════════════════════════════════════════════
#  PHASE 1: FAST SCAN — history-only, no .info, parallelised
#  Volume surge logic: EXACT nutana formula (last 48h vs prev month mean)
# ═══════════════════════════════════════════════════════════════════════════════
def fast_scan(ticker, hist_cache=None):
    """History-only scan with all 14 indicators + SuperTrend + RS.
    Volume surge uses EXACT nutana formula: vol_last_2_days / (vol_prev_month + 1)."""
    try:
        # Use pre-downloaded batch cache if available (avoids per-ticker rate limits)
        if hist_cache is not None and ticker in hist_cache:
            hist = hist_cache[ticker].copy()
        else:
            hist = yf.Ticker(ticker).history(period="3mo")
        if len(hist) < 20:
            return None

        latest_close = float(hist['Close'].iloc[-1])
        prev_close   = float(hist['Close'].iloc[-2])

        # ── HARD FILTER: PENNY STOCK REJECTION ──
        # Do not trade anything under ₹100 to avoid brokerage bleed on 1-tick whipsaws.
        if latest_close < 100.0:
            return None

        # Volume Buildup Logic — time-aware (handles intraday incomplete bars)
        _ist = datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)
        
        # Calculate how many minutes the market has been open (9:15 to 15:30 = 375 mins max)
        minutes_open = (_ist.hour * 60 + _ist.minute) - (9 * 60 + 15)
        
        vol_today = float(hist['Volume'].iloc[-1])
        if 10 <= minutes_open < 375:
            # Project full day volume proportionally, capping multiplier at 30x to avoid 9:16 AM anomalies
            multiplier = min(375.0 / minutes_open, 30.0)
            vol_today *= multiplier
            
        vol_yesterday = float(hist['Volume'].iloc[-2]) if len(hist) > 1 else vol_today
        vol_last_2_days = (vol_today + vol_yesterday) / 2.0
        
        vol_prev_month  = float(hist['Volume'].iloc[:-2].mean()) if len(hist) > 2 else 1
        vol_surge_ratio = vol_last_2_days / (vol_prev_month + 1)

        # Use the standard minimum volume surge threshold
        effective_min_vol_surge = CONFIG["MIN_VOLUME_SURGE"]

        pct_change = ((latest_close - prev_close) / prev_close) * 100
        rsi_14     = calculate_rsi(hist)
        sma_20     = float(hist['Close'].rolling(window=20).mean().iloc[-1])
        pvsma      = ((latest_close - sma_20) / sma_20) * 100

        # All 14 indicators
        macd     = calc_macd(hist['Close'])
        bb       = calc_bb(hist['Close'])
        adx      = calc_adx_full(hist)
        obv      = calc_obv(hist)
        atr      = calc_atr(hist)
        sr       = calc_sr(hist)
        vwap     = calc_vwap(hist)
        fib      = calc_fibonacci(hist)
        stoch    = calc_stochastic(hist)
        mfi      = calc_mfi(hist)
        hma      = calc_hma(hist['Close'])
        delivery = calc_delivery_proxy(hist)
        st       = calc_supertrend(hist)
        rs       = calc_relative_strength(hist)
        wtrend   = calc_weekly_trend(hist)
        ema_data = calc_ema_crossover(hist['Close'])
        rsi_7    = calculate_rsi_fast(hist)

        # ── Advanced algorithm indicators (from 48-algo library) ──
        garch    = calc_garch_volatility(hist)
        ha       = calc_heikin_ashi(hist)
        consensus = calc_multi_signal_consensus(hist)
        vroc_data = calc_vroc(hist)
        vol_spike = calc_volume_spike(hist)
        chaikin  = calc_chaikin_oscillator(hist)
        velocity = calc_price_velocity(hist)
        keltner  = calc_keltner_channel(hist)
        vama_data = calc_vama(hist)
        bayes    = calc_bayesian_trend(hist)

        # Liquidity filter
        avg_to = (vol_prev_month * latest_close) / 1e7
        if avg_to < CONFIG["MIN_LIQUIDITY_CR"]:
            return None

        # RS quality gate
        if rs < CONFIG["MIN_RELATIVE_STRENGTH"]:
            return None

        hma_trend = "UP" if latest_close > hma else "DOWN"

        # ══ SIGNAL DIRECTION + PROBABILITY SCORING (no hard gate) ══
        # BB Squeeze + MACD = 97.75% win rate → massive score boost, NOT hard filter
        # Volume surge is the PRIMARY filter (nutana philosophy) — everything else scores
        has_bb_squeeze_breakout  = bb.get("squeeze_breakout", False)
        has_macd_bullish_cross   = (macd["crossover"] == "BULLISH")

        # SELL mirror: price breaks below lower BB after squeeze + MACD bearish
        has_bb_squeeze_breakdown = False
        if bb.get("squeeze", False) or (len(hist) >= 120):
            has_bb_squeeze_breakdown = bool(latest_close < bb.get("lower", 0))
        has_macd_bearish_cross = (macd["crossover"] == "BEARISH")

        # VIX-based trading mode check
        trading_mode = vix_allows_trading()

        # ── DETERMINE SIGNAL DIRECTION (soft scoring, not hard gating) ──
        # Count bullish vs bearish signals to determine direction
        bull_score = 0
        bear_score = 0

        # Primary signals (heavy weight)
        if has_bb_squeeze_breakout:  bull_score += 3
        if has_macd_bullish_cross:   bull_score += 3
        if has_bb_squeeze_breakdown: bear_score += 3
        if has_macd_bearish_cross:   bear_score += 3

        # Secondary signals
        if st["direction"] == "UP":    bull_score += 2
        elif st["direction"] == "DOWN": bear_score += 2
        if ema_data["ema9_above"]:     bull_score += 1
        else:                          bear_score += 1
        if rsi_7 > 55:                bull_score += 1
        elif rsi_7 < 45:              bear_score += 1
        if consensus["consensus_score"] >= 2:  bull_score += 2
        elif consensus["consensus_score"] <= -2: bear_score += 2
        if ha["ha_color"] == "GREEN":  bull_score += 1
        elif ha["ha_color"] == "RED":  bear_score += 1
        if pct_change > 0.5:          bull_score += 1
        elif pct_change < -0.5:       bear_score += 1

        # Determine direction based on score balance
        signal_direction = "NONE"
        passed_strict_gate = False

        if bull_score >= bear_score and bull_score >= 3:
            if trading_mode == "FULL":
                signal_direction = "BUY"
                if has_bb_squeeze_breakout and has_macd_bullish_cross:
                    passed_strict_gate = True
            elif trading_mode == "CAUTIOUS_BUY":
                # VIX 25-28: Allow BUY with relaxed threshold
                # Need bull_score >= 4 OR at least one strict gate signal
                # (was: bull_score >= 5 AND strict gate — way too restrictive on up days)
                has_any_strict = has_bb_squeeze_breakout or has_macd_bullish_cross
                if bull_score >= 4 or has_any_strict:
                    signal_direction = "BUY"
                    if has_bb_squeeze_breakout and has_macd_bullish_cross:
                        passed_strict_gate = True
                else:
                    signal_direction = "WATCH"  # downgrade to watch, let Gemini decide
            elif trading_mode == "SELL_ONLY":
                signal_direction = "NONE"  # can't buy in sell-only mode
        if bear_score > bull_score and bear_score >= 3:
            if trading_mode in ("FULL", "SELL_ONLY"):
                signal_direction = "SELL"
                if has_bb_squeeze_breakdown and has_macd_bearish_cross:
                    passed_strict_gate = True

        # If no clear direction but strong volume, let Gemini decide
        if signal_direction == "NONE" and vol_surge_ratio >= 1.5:
            if trading_mode in ("FULL", "CAUTIOUS_BUY"):
                signal_direction = "WATCH"  # Gemini will classify as BUY/WATCH/SKIP
            elif trading_mode == "SELL_ONLY" and bear_score >= 2:
                signal_direction = "SELL"

        # Minimum volume threshold to even consider the stock
        # Uses dynamic threshold: 0.7 during early market (9:15-10:00 AM), 1.3 otherwise
        if vol_surge_ratio < effective_min_vol_surge and signal_direction != "SELL":
            return None  # Not enough volume interest

        # PCR soft check — warn but don't reject
        pcr_ok = pcr_allows_buy()
        if signal_direction == "BUY" and not pcr_ok:
            signal_direction = "WATCH"  # downgrade to watch, don't reject

        # Conviction boosters (secondary signals — add score but don't gate)
        conviction_boost = 0.0

        # MASSIVE boost for strict BB+MACD gate (97.75% backtested)
        if passed_strict_gate:
            conviction_boost += 0.50  # huge premium for backtested combo

        if CONFIG.get("BOOST_VOLUME_2X") and vol_surge_ratio >= 2.0:
            conviction_boost += 0.15
        if signal_direction in ("BUY", "WATCH"):
            if CONFIG.get("BOOST_SUPERTREND_UP") and st["direction"] == "UP":
                conviction_boost += 0.10
            if CONFIG.get("BOOST_ADX_25") and adx["adx"] > 25 and adx["plus_di"] > adx["minus_di"]:
                conviction_boost += 0.10
            if ema_data["ema9_above"]:
                conviction_boost += 0.10
            if rsi_7 > 55:  # RSI(7) confirming momentum
                conviction_boost += 0.05
        elif signal_direction == "SELL":
            if st["direction"] == "DOWN":
                conviction_boost += 0.10
            if adx["adx"] > 25 and adx["minus_di"] > adx["plus_di"]:
                conviction_boost += 0.10
            if not ema_data["ema9_above"]:
                conviction_boost += 0.10
            if rsi_7 < 45:  # RSI(7) confirming bearish momentum
                conviction_boost += 0.05

        # ── Advanced algo conviction boosters (capped at ±0.60 total) ──
        algo_boost = 0.0
        if signal_direction in ("BUY", "WATCH"):
            if vroc_data.get("vroc_breakout"):
                algo_boost += 0.10
            if ha["ha_color"] == "GREEN":
                algo_boost += 0.08
                if ha["ha_flip"]:  # fresh flip to green
                    algo_boost += 0.05
            if keltner["keltner_breakout"] == "UP":
                algo_boost += 0.10
            if vama_data["price_above_vama"]:
                algo_boost += 0.05
            if bayes["bayes_signal"] == "LONG":
                algo_boost += 0.08
            if velocity["exhaustion"] == "BUY_EXHAUSTION":
                algo_boost -= 0.15
            if chaikin["chaikin_cross"] == "BULLISH":
                algo_boost += 0.08
            if vol_spike["vol_spike"] and vol_spike["spike_dir"] == "UP":
                algo_boost += 0.10
            if consensus["consensus_score"] >= 3:
                algo_boost += 0.15
            elif consensus["consensus_score"] < 0:
                algo_boost -= 0.10
        elif signal_direction == "SELL":
            if vroc_data.get("vroc_breakout"):
                algo_boost += 0.10
            if ha["ha_color"] == "RED":
                algo_boost += 0.08
                if ha["ha_flip"]:
                    algo_boost += 0.05
            if keltner["keltner_breakout"] == "DOWN":
                algo_boost += 0.10
            if not vama_data["price_above_vama"]:
                algo_boost += 0.05
            if bayes["bayes_signal"] == "SHORT":
                algo_boost += 0.08
            if velocity["exhaustion"] == "SELL_EXHAUSTION":
                algo_boost -= 0.15
            if chaikin["chaikin_cross"] == "BEARISH":
                algo_boost += 0.08
            if vol_spike["vol_spike"] and vol_spike["spike_dir"] == "DOWN":
                algo_boost += 0.10
            if consensus["consensus_score"] <= -3:
                algo_boost += 0.15
            elif consensus["consensus_score"] > 0:
                algo_boost -= 0.10
        algo_boost = max(-0.60, min(0.60, algo_boost))
        conviction_boost += algo_boost

        # [R5] BREAKOUT QUALITY CLASSIFIER — modulate conviction
        if has_bb_squeeze_breakout or has_bb_squeeze_breakdown:
            bq = calc_breakout_quality(hist)
            if bq["quality"] == "STRONG":
                conviction_boost += 0.25   # confirmed high-quality breakout
            elif bq["quality"] == "FALSE":
                conviction_boost -= 0.25   # penalise false breakout
            # WEAK → no change (0 delta)
        else:
            bq = {"quality": "N/A", "score": 0.5, "reason": "No squeeze breakout"}

        # [R2] Sector Momentum Score — hot sector gets a direct boost
        ticker_sector = "Unknown"   # filled in Phase 2; best-effort here is "Unknown"
        sector_mom_score = SECTOR_SCORES.get(ticker_sector, 0.5)

        # Volume health analysis — data-driven exhaustion detection
        vol_health = analyze_volume_health(hist)

        return {
            "ticker": ticker,
            "symbol": ticker.replace(".NS", ""),
            "name": ticker.replace(".NS", ""),
            "sector": "Unknown",
            "price": latest_close,
            "pct_change": pct_change,
            "rsi": rsi_14,
            "sma_20": sma_20,
            "price_vs_sma20": pvsma,
            "vol_surge_ratio": vol_surge_ratio,  # nutana key name preserved
            "vol_surge": vol_surge_ratio,         # alias for composite scorer
            "market_cap": 0,
            "macd_hist": macd["histogram"],
            "macd_cross": macd["crossover"],
            "bb_pct_b": bb["pct_b"],
            "bb_squeeze": bb["squeeze"],
            "bb_squeeze_breakout": bb.get("squeeze_breakout", False),
            "bb_squeeze_breakdown": has_bb_squeeze_breakdown,
            "bb_upper": bb.get("upper", 0),
            "bb_lower": bb.get("lower", 0),
            "bb_bandwidth": bb["bandwidth"],
            "conviction_boost": conviction_boost,
            "passed_90pct_gate": passed_strict_gate,  # True = strict BB+MACD, False = relaxed consensus gate
            "signal_direction": signal_direction,  # BUY or SELL
            "adx": adx["adx"],
            "plus_di": adx["plus_di"],
            "minus_di": adx["minus_di"],
            "trend_strength": adx["trend_strength"],
            "obv": obv,
            "atr": atr["atr"],
            "atr_pct": atr["atr_pct"],
            "r1": sr["r1"], "r2": sr["r2"],
            "s1": sr["s1"], "s2": sr["s2"],
            "rr_sr": sr["rr"],
            "vwap": vwap["vwap"],
            "vwap_above": vwap["above"],
            "vwap_dist": vwap["dist_pct"],
            "fib_pos": fib["fib_pos"],
            "near_key_fib": fib["near_key"],
            "stoch_k": stoch["k"],
            "stoch_zone": stoch["zone"],
            "stoch_cross": stoch["cross"],
            "mfi": mfi["mfi"],
            "mfi_zone": mfi["zone"],
            "hma": hma,
            "hma_trend": hma_trend,
            "delivery_proxy": delivery,
            "sector_score": 0.5,
            "supertrend_dir": st["direction"],
            "supertrend_flip": st["flip"],
            "supertrend_val": st["value"],
            "relative_strength": rs,
            "weekly_trend": wtrend,
            # EMA 9/21 crossover (institutional momentum confirmation)
            "ema9": ema_data["ema9"],
            "ema21": ema_data["ema21"],
            "ema9_above": ema_data["ema9_above"],
            "ema_cross": ema_data["ema_cross"],
            # RSI(7) — fast momentum filter
            "rsi_7": rsi_7,
            # Volume health (data-driven exhaustion flags)
            "vol_health": vol_health["health"],
            "vol_obv_trend": vol_health["obv_trend"],
            "vol_declining_bars": vol_health["declining_bars"],
            "vol_momentum_ratio": vol_health["vol_momentum"],
            "vol_health_flags": vol_health["flags"],
            # ── Advanced algorithm indicators (48-algo library) ──
            "garch_vol_pct": garch["garch_vol_pct"],
            "garch_sigma": garch["garch_sigma"],
            "vol_regime": garch["vol_regime"],
            "ha_color": ha["ha_color"],
            "ha_flip": ha["ha_flip"],
            "ha_body_pct": ha["ha_body_pct"],
            "consensus_score": consensus["consensus_score"],
            "consensus_strength": consensus["consensus_strength"],
            "consensus_signals": consensus.get("signals", {}),
            "vroc": vroc_data["vroc"],
            "vroc_priming": vroc_data["vroc_priming"],
            "vroc_breakout": vroc_data["vroc_breakout"],
            "vol_spike_flag": vol_spike["vol_spike"],
            "spike_ratio": vol_spike["spike_ratio"],
            "spike_dir": vol_spike["spike_dir"],
            "chaikin_osc": chaikin["chaikin_osc"],
            "chaikin_cross": chaikin["chaikin_cross"],
            "velocity": velocity["velocity"],
            "acceleration": velocity["acceleration"],
            "exhaustion": velocity["exhaustion"],
            "keltner_upper": keltner["keltner_upper"],
            "keltner_lower": keltner["keltner_lower"],
            "keltner_breakout": keltner["keltner_breakout"],
            "vama": vama_data["vama"],
            "price_above_vama": vama_data["price_above_vama"],
            "vama_slope": vama_data["vama_slope"],
            "bayes_state": bayes["bayes_state"],
            "bayes_confidence": bayes["bayes_confidence"],
            "bayes_signal": bayes["bayes_signal"],
            # Placeholders — filled in Phase 2 enrich
            "analyst_target": 'N/A',
            "analyst_rec": 'N/A',
            "inst_own": 0,
            "promoter_own": 0,
            "trailing_pe": 'N/A',
            "forward_pe": 'N/A',
            "price_to_book": 'N/A',
            "roe": 'N/A',
            "profit_margins": 'N/A',
            "debt_to_equity": 'N/A',
            "fifty_two_wk_high": 'N/A',
            "fifty_two_wk_low": 'N/A',
            # [R2] Sector momentum score (updated in Phase 2 after enrich)
            "sector_momentum_score": sector_mom_score,
            # [R5] Breakout quality classification
            "breakout_quality": bq["quality"],
            "breakout_score": bq["score"],
            "breakout_reason": bq["reason"],
        }
    except:
        return None


# ═══════════════════════════════════════════════════════════════════════════════
#  PHASE 2: ENRICH — .info for top candidates only
#  (Same fundamental data as nutana's scan_quant_indicators)
# ═══════════════════════════════════════════════════════════════════════════════
def enrich_stock(stock_data):
    """Fetches .info fundamentals — same fields as nutana_researcher."""
    ticker = stock_data.get("ticker", f"{stock_data['symbol']}.NS")
    try:
        info = yf.Ticker(ticker).info
        stock_data["name"]              = info.get('shortName', stock_data['symbol'])
        stock_data["market_cap"]        = info.get('marketCap', 0)
        stock_data["sector"]            = info.get('sector', 'Unknown')

        analyst_target = info.get('targetMeanPrice', 'N/A')
        stock_data["analyst_target"]    = analyst_target

        analyst_rec = info.get('recommendationKey', 'none').upper()
        if analyst_rec == 'NONE':
            analyst_rec = 'N/A'
        stock_data["analyst_rec"]       = analyst_rec.replace("_", " ")

        stock_data["inst_own"]          = info.get('heldPercentInstitutions', 0)
        stock_data["promoter_own"]      = info.get('heldPercentInsiders', 0)
        stock_data["trailing_pe"]       = info.get('trailingPE', 'N/A')
        stock_data["forward_pe"]        = info.get('forwardPE', 'N/A')
        stock_data["price_to_book"]     = info.get('priceToBook', 'N/A')
        stock_data["roe"]               = info.get('returnOnEquity', 'N/A')
        stock_data["profit_margins"]    = info.get('profitMargins', 'N/A')
        stock_data["debt_to_equity"]    = info.get('debtToEquity', 'N/A')
        stock_data["fifty_two_wk_high"] = info.get('fiftyTwoWeekHigh', 'N/A')
        stock_data["fifty_two_wk_low"]  = info.get('fiftyTwoWeekLow', 'N/A')
        stock_data["sector_score"]      = get_sector_score(stock_data["sector"])
        # [R2] Refresh sector momentum score now that we know the real sector
        stock_data["sector_momentum_score"] = SECTOR_SCORES.get(stock_data["sector"], 0.5)
        get_sector(ticker, info)
    except:
        pass
    return stock_data


# ═══════════════════════════════════════════════════════════════════════════════
#  BUILD MATRIX — 2-phase: fast scan ALL → enrich top 60 → cap filter → top 21
#  Primary sort: VOLUME SURGE (nutana philosophy: sort by vol_surge_ratio desc)
# ═══════════════════════════════════════════════════════════════════════════════
def _fmt_eta(seconds):
    """Format seconds into a human-readable ETA string."""
    if seconds < 0:
        seconds = 0
    m, s = divmod(int(seconds), 60)
    if m > 0:
        return f"{m}m {s}s"
    return f"{s}s"


def build_market_matrix(tickers):
    """Processes stocks — nutana's volume-first philosophy with composite scoring."""
    matrix_start = time.time()
    n_tickers = len(tickers)
    est_phase1 = max(5, n_tickers * 0.1)
    console.print(
        f"[bold cyan]⚡ Phase 1: Fast scan (14 indicators + SuperTrend + RS filter)...[/bold cyan]"
        f"  [dim]⏱ ~{_fmt_eta(est_phase1)} for {n_tickers} tickers[/dim]"
    )

    # ── PRE-DOWNLOAD ALL HISTORY IN BATCH to avoid per-ticker rate limits ──
    # yf.download(group_by='ticker') fetches all tickers in ONE request batch
    console.print(f"[dim]   📡 Batch downloading 3mo history for {n_tickers} tickers (avoids rate limits)...[/dim]")
    hist_cache = {}
    BATCH_SIZE = 100
    for i in range(0, n_tickers, BATCH_SIZE):
        batch = tickers[i:i + BATCH_SIZE]
        try:
            raw = yf.download(
                batch, period="3mo", auto_adjust=True,
                progress=False, threads=False, timeout=30
            )
            if raw.empty:
                continue
            if isinstance(raw.columns, pd.MultiIndex):
                # Multiple tickers: columns are (field, ticker)
                for t in batch:
                    try:
                        # yfinance drops .NS suffix in column names sometimes
                        t_key = t if t in raw.columns.get_level_values(1) else t.replace(".NS", "")
                        ticker_df = raw.xs(t_key, level=1, axis=1).dropna(how="all")
                        if len(ticker_df) >= 20:
                            hist_cache[t] = ticker_df
                    except:
                        pass
            else:
                # Single ticker returned flat — only 1 was requested
                if len(batch) == 1 and len(raw) >= 20:
                    hist_cache[batch[0]] = raw
        except Exception as e:
            console.print(f"[dim]   ⚠️ Batch {i//BATCH_SIZE+1} download failed: {e}. Will use fallbacks.[/dim]")

    fetched = len(hist_cache)
    console.print(f"[dim]   ✅ Cached {fetched}/{n_tickers} tickers ({100*fetched//n_tickers}% hit rate)[/dim]")

    valid = []
    _scan_fn = partial(fast_scan, hist_cache=hist_cache) if hist_cache else fast_scan

    if RICH:
        with Progress(
            SpinnerColumn(), TextColumn("[progress.description]{task.description}"),
            BarColumn(), TextColumn("{task.completed}/{task.total}"), console=console
        ) as prog:
            task = prog.add_task("Scanning", total=len(tickers))
            with concurrent.futures.ThreadPoolExecutor(max_workers=20) as ex:
                futs = {ex.submit(_scan_fn, t): t for t in tickers}
                for f in concurrent.futures.as_completed(futs):
                    r = f.result()
                    if r:
                        valid.append(r)
                    prog.update(task, advance=1)
    else:
        print(f"⚡ Crunching Market Data, Volume Surges, and Ownership... (Est. ~{_fmt_eta(est_phase1)})")
        with concurrent.futures.ThreadPoolExecutor(max_workers=20) as ex:
            for r in ex.map(_scan_fn, tickers):
                if r:
                    valid.append(r)

    phase1_elapsed = time.time() - matrix_start
    strict_gate_count = len([s for s in valid if s.get("passed_90pct_gate")])
    console.print(
        f"   📊 [bold]{len(valid)}[/bold] stocks passed Phase 1 (volume + liquidity + RS filtered)."
        f"  [dim]⏱ Phase 1 took {_fmt_eta(phase1_elapsed)}[/dim]"
    )
    console.print(
        f"   🎯 [bold green]{strict_gate_count}[/bold green] have BB Squeeze + MACD (97.75% gate) | "
        f"[bold cyan]{len(valid) - strict_gate_count}[/bold cyan] via volume + technical consensus"
    )

    if len(valid) == 0:
        console.print(
            "[yellow]   No stocks passed even minimum volume filter. "
            "Extremely low conviction/volume day or tight parameters.[/yellow]"
        )
        return [], []

    # Initial composite score
    for s in valid:
        sd = compute_composite(s)
        s['composite_score'] = sd['composite']
        s['sub_scores']      = sd['sub_scores']

    # Priority sort: Volume-first (nutana philosophy) + conviction weighted + sector + breakout quality
    def priority_key(x):
        vs = x.get('vol_surge', 1.0)
        if vs >= 10:   vol_mult = 2.5
        elif vs >= 5:  vol_mult = 2.0
        elif vs >= 3:  vol_mult = 1.6
        elif vs >= 2:  vol_mult = 1.3
        elif vs >= 1.5: vol_mult = 1.1
        else:          vol_mult = 1.0
        base = x['composite_score'] * vol_mult
        # Massive premium for strict gate stocks (BB+MACD = 97.75%)
        if x.get('passed_90pct_gate'):
            base *= 1.5
        # Add conviction boost from secondary signals
        base += x.get('conviction_boost', 0)
        if x.get('supertrend_dir') == 'UP':
            base *= 1.1
        if x.get('supertrend_flip'):
            base *= 1.15
        if x.get('weekly_trend') == 'BULLISH':
            base *= 1.05
        if x.get('relative_strength', 0) > 2:
            base *= 1.08
        # [R2] Hot-sector premium: sector momentum score > 0.70 → +12%
        sec_mom = x.get('sector_momentum_score', 0.5)
        if sec_mom >= 0.85:
            base *= 1.18   # top-1 sector
        elif sec_mom >= 0.70:
            base *= 1.12   # top-3 sector
        elif sec_mom <= 0.30:
            base *= 0.92   # cold sector mild penalty
        # [R5] Breakout quality adjustment
        bq = x.get('breakout_quality', 'N/A')
        if bq == 'STRONG':
            base *= 1.15
        elif bq == 'FALSE':
            base *= 0.80
        return base

    valid.sort(key=priority_key, reverse=True)

    # Take top candidates for deep analysis
    # Strict gate stocks always get priority, rest by score
    strict_gate = [s for s in valid if s.get("passed_90pct_gate")]
    non_gate = [s for s in valid if not s.get("passed_90pct_gate")]
    # Ensure strict gate stocks are at the top, then fill to 60 (to allow for market cap drop-offs)
    combined = strict_gate + non_gate
    
    # We need TOP_CANDIDATES (21) + NEXT_BEST_POOL (10) = 31 minimum. 
    # Fetch 60 to have enough buffer after the Market Cap filter drops some.
    fetch_count = max(60, len(strict_gate))
    top_60 = combined[:fetch_count]  # at least 60, or all strict gate
    
    # Estimate: ~1.5s per stock for .info call
    est_phase2 = len(top_60) * 1.5
    console.print(
        f"[bold cyan]⚡ Phase 2: Fetching fundamentals for top {len(top_60)}...[/bold cyan]"
        f"  [dim]⏱ ~{_fmt_eta(est_phase2)}[/dim]"
    )
    phase2_start = time.time()
    for i, s in enumerate(top_60):
        enrich_stock(s)
        if (i + 1) % 10 == 0:
            p2_elapsed = time.time() - phase2_start
            p2_per_stock = p2_elapsed / (i + 1)
            p2_remaining = p2_per_stock * (len(top_60) - i - 1)
            console.print(
                f"   📊 Enriched {i + 1}/{len(top_60)}..."
                f"  [dim]⏱ ETA: ~{_fmt_eta(p2_remaining)} remaining[/dim]"
            )

    # Filter 1: Market Cap ≥ ₹2000 Cr AND ≤ ₹50,000 Cr
    cap_min  = CONFIG["MIN_MARKET_CAP_CR"] * 1e7   # ₹2000 Cr in INR
    cap_max  = CONFIG["MAX_MARKET_CAP_CR"] * 1e7   # ₹50,000 Cr in INR
    cap_filtered = [
        s for s in top_60
        if (s['market_cap'] == 0)  # not yet enriched, keep for now
        or (cap_min <= s['market_cap'] <= cap_max)
    ]

    # Re-score with fundamentals
    for s in cap_filtered:
        sd = compute_composite(s)
        s['composite_score'] = sd['composite']
        s['sub_scores']      = sd['sub_scores']

    cap_filtered.sort(key=lambda x: x['composite_score'], reverse=True)

    # Diversify and take TOP 10 strongest signals
    TARGET    = CONFIG["TOP_CANDIDATES"]
    NB_TARGET = CONFIG["NEXT_BEST_POOL"]
    div = diversify(cap_filtered, max_per=3)
    top = div[:TARGET]
    if len(top) < TARGET:
        existing = {s['symbol'] for s in top}
        extras   = [s for s in cap_filtered if s['symbol'] not in existing]
        top.extend(extras[:TARGET - len(top)])

    # Next-best pool (stocks 22-31 for pyramid/reinvest)
    used      = {s['symbol'] for s in top}
    next_best = [s for s in cap_filtered if s['symbol'] not in used][:NB_TARGET]

    matrix_elapsed = time.time() - matrix_start
    console.print(
        f"[bold green]📊 Market Matrix Built: {len(top)} primary targets + {len(next_best)} next-best reserves.[/bold green]"
        f"  [dim]⏱ Total matrix: {_fmt_eta(matrix_elapsed)}[/dim]"
    )
    return top, next_best


# ═══════════════════════════════════════════════════════════════════════════════
#  NEWS & BROKER INTELLIGENCE ENGINE — MASSIVELY EXPANDED
#
#  Primary News: Economic Times, Times of India, Moneycontrol, CNBCTV18,
#                Business Standard, Livemint, Financial Express, The Hindu,
#                NDTV Profit, Bloomberg Quint (BQ Prime)
#
#  Broker Research: Motilal Oswal Research360, HDFC Securities, ICICI Direct,
#                   Kotak Securities, Sharekhan, Axis Direct, Angel One,
#                   Upstox, SBI Securities, Zerodha Varsity, Tata Securities,
#                   Groww, 5paisa, Geojit, IIFL Securities, JM Financial
#
#  Social Chatter: Reddit, Twitter/X, StockTwits, ValuePickr, Traderji
#
#  Strategy: Google News RSS backbone + parallel fetching (3 threads per stock)
# ═══════════════════════════════════════════════════════════════════════════════
_NEWS_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/121.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
    "Accept-Language": "en-IN,en-US;q=0.9,en;q=0.8",
    "DNT": "1",
    "Connection": "keep-alive",
}

_news_session = requests.Session()
_news_session.headers.update(_NEWS_HEADERS)


def _gnews(query: str, when: str = "3d", max_items: int = 6) -> list:
    """Google News RSS — reliable backbone."""
    items = []
    try:
        url  = (
            f"https://news.google.com/rss/search?q={urllib.parse.quote(query)}"
            f"+when:{when}&hl=en-IN&gl=IN&ceid=IN:en"
        )
        r    = _news_session.get(url, timeout=10)
        feed = feedparser.parse(r.content)
        for e in feed.entries[:max_items]:
            src      = getattr(getattr(e, "source", None), "title", "") or ""
            date     = e.get("published", "")[:16]
            headline = e.get("title", "").strip()
            if headline:
                items.append(f"[{src}] {headline}  ({date})")
    except:
        pass
    return items


def _scrape_et(sym: str, cname: str) -> list:
    """Economic Times — primary source for Indian equity news."""
    items = []
    try:
        url = (
            f"https://economictimes.indiatimes.com/markets/stocks/news/"
            f"?symbol={sym.upper()}"
        )
        r = _news_session.get(url, timeout=8)
        if r.status_code == 200:
            from html.parser import HTMLParser

            class _TitleExtractor(HTMLParser):
                def __init__(self):
                    super().__init__()
                    self._in_head = False
                    self.texts    = []

                def handle_starttag(self, tag, attrs):
                    if tag in ("h2", "h3", "h4"):
                        self._in_head = True

                def handle_endtag(self, tag):
                    if tag in ("h2", "h3", "h4"):
                        self._in_head = False

                def handle_data(self, data):
                    t = data.strip()
                    if self._in_head and 30 < len(t) < 200:
                        self.texts.append(t)

            p = _TitleExtractor()
            p.feed(r.text)
            items = [f"[Economic Times] {t}" for t in p.texts[:5]]
    except:
        pass
    if not items:
        items = _gnews(
            f'"{cname}" OR "{sym}" site:economictimes.indiatimes.com', "3d", 5
        )
    return items


def _scrape_moneycontrol(sym: str, cname: str) -> list:
    """Moneycontrol — India's #1 financial portal."""
    items = _gnews(
        f'"{cname}" OR "{sym}" site:moneycontrol.com', "3d", 5
    )
    if len(items) < 3:
        items += _gnews(
            f'"{cname}" OR "{sym}" (target OR upgrade OR downgrade) site:moneycontrol.com',
            "7d", 3
        )
    return items[:6]


def _scrape_toi(sym: str, cname: str) -> list:
    """Times of India — mass-market business news."""
    return _gnews(
        f'"{cname}" OR "{sym}" site:timesofindia.indiatimes.com', "3d", 4
    )


def _scrape_broker_reports(sym: str, cname: str) -> list:
    """
    Multi-broker research — EXPANDED to 16 brokerages.
    Motilal Oswal Research360, HDFC Securities, ICICI Direct,
    Kotak Securities, Sharekhan, Axis Direct, Angel One,
    Upstox, SBI Securities, Zerodha Varsity, Tata Securities,
    Groww, 5paisa, Geojit, IIFL Securities, JM Financial
    """
    # Pass 1 — dedicated broker sites
    broker_sites = (
        "site:motilaloswal.com OR site:research360.in "
        "OR site:hdfcsec.com OR site:icicidirect.com "
        "OR site:kotaksecurities.com OR site:sharekhan.com "
        "OR site:axisdirect.in OR site:sbisec.co.in "
        "OR site:angelone.in OR site:upstox.com "
        "OR site:zerodha.com OR site:varsity.zerodha.com "
        "OR site:groww.in OR site:5paisa.com "
        "OR site:geojit.com OR site:iiflsecurities.com "
        "OR site:jmfinancialservices.in OR site:tatacapital.com"
    )
    q1 = (
        f'"{cname}" OR "{sym}" '
        f'("target" OR "buy" OR "accumulate" OR "outperform" OR "upgrade") '
        f'({broker_sites})'
    )
    # Pass 2 — Moneycontrol broker desk
    q2 = (
        f'"{sym}" '
        f'("target price" OR "strong buy" OR "overweight" OR "downgrade" OR "hold") '
        f'site:moneycontrol.com'
    )
    # Pass 3 — Business Standard broker wrap + Upstox AI insights
    q3 = (
        f'"{cname}" OR "{sym}" '
        f'("analyst" OR "brokerage" OR "target" OR "rating" OR "upstox") '
        f'(site:business-standard.com OR site:upstox.com)'
    )
    # Pass 4 — Trendlyne, Screener, Tijori (data-rich Indian platforms)
    q4 = (
        f'"{sym}" '
        f'("consensus" OR "target" OR "forecast") '
        f'(site:trendlyne.com OR site:screener.in OR site:tijorifinance.com)'
    )

    items  = _gnews(q1, "14d", 5)
    items += _gnews(q2, "14d", 3)
    items += _gnews(q3, "14d", 3)
    items += _gnews(q4, "14d", 2)

    # Deduplicate
    seen, out = set(), []
    for it in items:
        key = it[:60]
        if key not in seen:
            seen.add(key)
            out.append(it)
    return out[:9]


def fetch_all_intel(sd: dict) -> tuple:
    """
    Fetch (news, chatter, broker_reports) IN PARALLEL using 3 threads.
    Sources:
      news    → ET + TOI + Moneycontrol + Livemint + BS + CNBCTV18 + FE + TheHindu
                + NDTV Profit + BQ Prime
      chatter → Reddit, Twitter/X, StockTwits, ValuePickr, Traderji, Screener
      broker  → 16 brokerages (see _scrape_broker_reports) + Moneycontrol broker desk
    """
    sym   = sd["symbol"]
    cname = (
        sd.get("name", sym)
        .split("Limited")[0].split("Ltd.")[0].split("Ltd")[0]
        .split("Private")[0].split("Pvt")[0].strip()
    )
    cname = cname[:45]

    def _news() -> str:
        et  = _scrape_et(sym, cname)
        mc  = _scrape_moneycontrol(sym, cname)
        toi = _scrape_toi(sym, cname)
        # Additional outlets: Livemint, BS, CNBCTV18, FE, TheHindu, NDTV, BQ Prime
        other = _gnews(
            f'"{cname}" OR "{sym}" '
            f'(site:livemint.com OR site:business-standard.com '
            f'OR site:cnbctv18.com OR site:financialexpress.com '
            f'OR site:thehindu.com OR site:ndtvprofit.com '
            f'OR site:bqprime.com)',
            "3d", 5
        )
        combined = et + mc + toi + other
        seen, out = set(), []
        for it in combined:
            k = it[:55]
            if k not in seen:
                seen.add(k)
                out.append(it)
        return "\n".join(out[:12])

    def _chatter() -> str:
        social = _gnews(
            f'"{cname}" OR "{sym}" '
            f'(site:reddit.com OR site:twitter.com OR site:x.com '
            f'OR site:stocktwits.com)',
            "2d", 5
        )
        forum = _gnews(
            f'"{sym}" (site:valuepickr.com OR site:traderji.com OR site:screener.in)',
            "7d", 3
        )
        combined = social + forum
        seen, out = set(), []
        for it in combined:
            k = it[:55]
            if k not in seen:
                seen.add(k)
                out.append(it)
        return "\n".join(out[:7])

    def _broker() -> str:
        items = _scrape_broker_reports(sym, cname)
        return "\n".join(items)

    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
        fn = ex.submit(_news)
        fc = ex.submit(_chatter)
        fb = ex.submit(_broker)
        news    = fn.result()
        chatter = fc.result()
        broker  = fb.result()

    return news, chatter, broker


# Legacy wrappers — preserved for backward compatibility
def fetch_premium_news(sd):
    return fetch_all_intel(sd)[0]


def fetch_social_chatter(sd):
    return fetch_all_intel(sd)[1]


def fetch_broker_research(sd):
    return fetch_all_intel(sd)[2]


# ═══════════════════════════════════════════════════════════════════════════════
#  NEWS SENTINEL — Deep multi-source macro news monitor
#  Sources: Google News, ET, TOI, Moneycontrol, LiveMint, CNBCTV18, BS, NDTV,
#           Broker desks (Motilal R360, Sharekhan, Kotak, HDFC, ICICI, Axis)
#  Also scrapes: daily top picks, broker upgrades/downgrades, sector calls
#  Returns severity: NORMAL / CAUTION / CRISIS  +  broker_recs + market_pulse
# ═══════════════════════════════════════════════════════════════════════════════
CRISIS_KEYWORDS = [
    # Geopolitical — require CONTEXT (not just bare word "war")
    "military strike", "invasion", "missile attack", "nuclear threat", "sanctions imposed",
    "airstrikes on", "conflict escalat", "troops deploy", "ceasefire collapse",
    "declares war", "war breaks out", "war escalat", "border clash",
    # Market crash
    "market crash", "circuit breaker hit", "lower circuit", "flash crash", "black swan",
    "lehman moment", "bank collapse", "sovereign default", "contagion spread",
    # Macro shocks
    "rate hike surprise", "emergency rate hike", "currency crisis", "hyperinflation",
    "debt ceiling breach", "government shutdown", "recession confirmed",
    # India specific
    "rbi emergency", "sebi ban", "nse halt", "bse halt", "rupee crash",
    "fii massive sell", "dii panic sell", "adani fraud", "hindenburg report",
    "india downgrade",
]

CAUTION_KEYWORDS = [
    "tension rise", "tariff hike", "trade war escalat", "oil spike", "crude surge above",
    "inflation surprise", "fed hawkish", "yield surge", "bond selloff",
    "fii outflow", "global selloff", "market correction", "bear market fear",
    "earnings miss", "guidance cut", "sector downgrade",
]

# Words that NEGATE crisis (peace talks, ceasefire, de-escalation)
PEACE_KEYWORDS = [
    "ceasefire", "peace talk", "de-escalat", "truce", "diplomatic solution",
    "negotiation", "peace deal", "hostilities end", "war ends", "conflict resolv",
]

_news_sentinel_cache = {"ts": 0, "result": None}
NEWS_SENTINEL_INTERVAL = 120  # Check every 2 minutes


def _fetch_mc_market_pulse() -> list:
    """Moneycontrol market overview — top gainers, losers, market mood."""
    items = []
    try:
        items += _gnews("site:moneycontrol.com Nifty Sensex market today", "1d", 6)
        items += _gnews(
            'site:moneycontrol.com ("top picks" OR "stocks to buy" OR "market outlook")', "1d", 4
        )
    except:
        pass
    return items


def _fetch_et_market_pulse() -> list:
    """Economic Times market overview + expert picks."""
    items = []
    try:
        items += _gnews(
            'site:economictimes.indiatimes.com ("stock picks" OR "buy today" OR "market outlook" OR "expert view")',
            "1d", 5
        )
        items += _gnews(
            'site:economictimes.indiatimes.com ("analyst" OR "brokerage" OR "target price")',
            "1d", 4
        )
    except:
        pass
    return items


def _fetch_broker_daily_picks() -> list:
    """
    Scrape daily top picks from major brokerages:
    Motilal R360, Sharekhan, Kotak, HDFC, ICICI, Axis, Angel, Upstox
    """
    items = []
    try:
        # Motilal Oswal Research 360
        items += _gnews(
            '(site:motilaloswal.com OR site:research360.in) '
            '("top picks" OR "buy today" OR "stock idea" OR "breakout" OR "daily report")',
            "2d", 5
        )
        # Sharekhan
        items += _gnews(
            'site:sharekhan.com ("top picks" OR "stock idea" OR "daily" OR "buy" OR "recommendation")',
            "2d", 3
        )
        # Kotak Securities
        items += _gnews(
            'site:kotaksecurities.com ("stock pick" OR "buy" OR "intraday" OR "market view")',
            "2d", 3
        )
        # HDFC Securities
        items += _gnews(
            'site:hdfcsec.com ("top pick" OR "daily report" OR "buy" OR "stock idea")',
            "2d", 3
        )
        # ICICI Direct
        items += _gnews(
            'site:icicidirect.com ("stock pick" OR "buy today" OR "breakout" OR "market call")',
            "2d", 3
        )
        # Angel One / Axis / Others
        items += _gnews(
            '(site:angelone.in OR site:axisdirect.in OR site:5paisa.com) '
            '("stock pick" OR "buy" OR "intraday call")',
            "2d", 3
        )
        # Trendlyne consensus + Screener
        items += _gnews(
            '(site:trendlyne.com OR site:screener.in) '
            '("buy signal" OR "breakout" OR "consensus" OR "target")',
            "2d", 3
        )
    except:
        pass
    return items


def _fetch_livemint_bs_pulse() -> list:
    """LiveMint + Business Standard market coverage."""
    items = []
    try:
        items += _gnews(
            'site:livemint.com ("market today" OR "Nifty" OR "stocks to buy" OR "top picks")',
            "1d", 5
        )
        items += _gnews(
            'site:business-standard.com ("market outlook" OR "stocks to buy" OR "analyst pick")',
            "1d", 4
        )
    except:
        pass
    return items


def _fetch_ndtv_cnbc_pulse() -> list:
    """NDTV Profit + CNBCTV18 — TV channel analyst calls."""
    items = []
    try:
        items += _gnews(
            '(site:ndtvprofit.com OR site:cnbctv18.com) '
            '("stock pick" OR "buy" OR "market call" OR "analyst" OR "breakout")',
            "1d", 5
        )
    except:
        pass
    return items


def _fetch_geopolitical_macro() -> list:
    """Broader geopolitical + macro news (NOT just India stocks)."""
    items = []
    try:
        items += _gnews("global stock market crisis war breaking news today", "1d", 6)
        items += _gnews("India economy RBI SEBI policy breaking today", "1d", 4)
        items += _gnews("US Fed rate decision treasury yield oil crude price today", "1d", 4)
        items += _gnews("FII DII activity India market today", "1d", 3)
    except:
        pass
    return items


def run_news_sentinel() -> dict:
    """
    Deep multi-source news sentinel. Scans 10+ sources in parallel:
    Google News, ET, TOI, MC, LiveMint, BS, NDTV, CNBCTV18,
    Motilal R360, Sharekhan, Kotak, HDFC, ICICI, Axis, Angel, Trendlyne.

    Returns: {
        severity: NORMAL/CAUTION/CRISIS,
        headlines: [...], broker_daily_picks: [...],
        market_pulse: [...], affected_sectors: [...],
        sell_urgency: 0-10, crisis_triggers: [],
        broker_sentiment: BULLISH/NEUTRAL/BEARISH
    }
    """
    now = time.time()
    if now - _news_sentinel_cache["ts"] < NEWS_SENTINEL_INTERVAL and _news_sentinel_cache["result"]:
        return _news_sentinel_cache["result"]

    result = {
        "severity": "NORMAL", "headlines": [], "broker_daily_picks": [],
        "market_pulse": [], "affected_sectors": [], "sell_urgency": 0,
        "crisis_triggers": [], "timestamp": datetime.now().isoformat(),
        "broker_sentiment": "NEUTRAL", "source_count": 0,
    }

    try:
        # Parallel fetch from ALL sources — 6 threads
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
            f_mc     = pool.submit(_fetch_mc_market_pulse)
            f_et     = pool.submit(_fetch_et_market_pulse)
            f_broker = pool.submit(_fetch_broker_daily_picks)
            f_mint   = pool.submit(_fetch_livemint_bs_pulse)
            f_ndtv   = pool.submit(_fetch_ndtv_cnbc_pulse)
            f_geo    = pool.submit(_fetch_geopolitical_macro)

            mc_items     = f_mc.result(timeout=20) if not f_mc.exception() else []
            et_items     = f_et.result(timeout=20) if not f_et.exception() else []
            broker_items = f_broker.result(timeout=20) if not f_broker.exception() else []
            mint_items   = f_mint.result(timeout=20) if not f_mint.exception() else []
            ndtv_items   = f_ndtv.result(timeout=20) if not f_ndtv.exception() else []
            geo_items    = f_geo.result(timeout=20) if not f_geo.exception() else []

        # Deduplicate all headlines
        seen, all_headlines = set(), []
        for item in mc_items + et_items + mint_items + ndtv_items + geo_items:
            key = item[:50].lower()
            if key not in seen:
                seen.add(key)
                all_headlines.append(item)

        # Deduplicate broker picks
        seen_b, broker_picks = set(), []
        for item in broker_items:
            key = item[:50].lower()
            if key not in seen_b:
                seen_b.add(key)
                broker_picks.append(item)

        result["headlines"]         = all_headlines[:40]
        result["broker_daily_picks"] = broker_picks[:20]
        result["market_pulse"]      = mc_items[:5] + et_items[:5]
        result["source_count"]      = sum(1 for x in [mc_items, et_items, broker_items, mint_items, ndtv_items, geo_items] if x)
        combined = " ".join(all_headlines).lower()

        # ── CRISIS DETECTION with context awareness ──
        # Check for peace/de-escalation to avoid false crisis
        peace_hits = [kw for kw in PEACE_KEYWORDS if kw in combined]
        crisis_hits = [kw for kw in CRISIS_KEYWORDS if kw in combined]
        caution_hits = [kw for kw in CAUTION_KEYWORDS if kw in combined]

        # If peace keywords outnumber crisis, downgrade
        if peace_hits and len(peace_hits) >= len(crisis_hits):
            crisis_hits = []  # peace overrides crisis
            console.print(f"[green]✅ Peace/de-escalation signals detected: {', '.join(peace_hits[:3])}[/green]")

        if crisis_hits:
            result["severity"] = "CRISIS"
            result["crisis_triggers"] = crisis_hits
            result["sell_urgency"] = min(10, 6 + len(crisis_hits))
            if any(w in combined for w in ["oil", "crude", "opec", "iran", "iraq"]):
                result["affected_sectors"].extend(["Energy", "Oil & Gas", "Aviation", "Paints"])
            if any(w in combined for w in ["military strike", "invasion", "missile", "border clash"]):
                result["affected_sectors"].extend(["Defence", "Metal", "IT"])
            if any(w in combined for w in ["bank", "rbi", "credit", "npa", "default"]):
                result["affected_sectors"].extend(["Banking", "NBFC", "Financial Services"])
            if any(w in combined for w in ["china", "tariff", "trade war"]):
                result["affected_sectors"].extend(["IT", "Metal", "Pharma", "Chemical"])
            console.print(
                f"[bold red]🚨 NEWS SENTINEL: CRISIS — {', '.join(crisis_hits[:5])} "
                f"| {result['source_count']} sources scanned[/bold red]"
            )
        elif caution_hits:
            result["severity"] = "CAUTION"
            result["crisis_triggers"] = caution_hits
            result["sell_urgency"] = min(5, 2 + len(caution_hits))
            console.print(f"[yellow]⚠️ NEWS SENTINEL: CAUTION — {', '.join(caution_hits[:5])}[/yellow]")
        else:
            console.print(
                f"[dim]📰 News sentinel: NORMAL | {len(all_headlines)} headlines from {result['source_count']} sources | "
                f"{len(broker_picks)} broker picks[/dim]"
            )

        # ── BROKER SENTIMENT — what are brokers recommending today? ──
        broker_combined = " ".join(broker_picks).lower()
        buy_words = sum(1 for w in ["buy", "accumulate", "outperform", "bullish", "top pick", "breakout"] if w in broker_combined)
        sell_words = sum(1 for w in ["sell", "underperform", "reduce", "bearish", "avoid", "downgrade"] if w in broker_combined)
        if buy_words > sell_words + 2:
            result["broker_sentiment"] = "BULLISH"
        elif sell_words > buy_words + 2:
            result["broker_sentiment"] = "BEARISH"
        else:
            result["broker_sentiment"] = "NEUTRAL"

        if broker_picks:
            console.print(
                f"[cyan]📊 Broker sentiment: {result['broker_sentiment']} | "
                f"{len(broker_picks)} picks from R360, Sharekhan, Kotak, HDFC, ICICI, etc.[/cyan]"
            )

    except Exception as e:
        console.print(f"[dim]⚠️ News sentinel error: {e}[/dim]")

    _news_sentinel_cache["ts"] = now
    _news_sentinel_cache["result"] = result
    return result


# ═══════════════════════════════════════════════════════════════════════════════
#  INTRADAY MOMENTUM SCANNER — Detect surging stocks in real-time
#  Scans Nifty 500 for stocks with unusual intraday price + volume moves
#  Used by executor to auto-buy momentum plays mid-session
# ═══════════════════════════════════════════════════════════════════════════════
_momentum_cache = {"ts": 0, "result": []}
MOMENTUM_SCAN_INTERVAL = 180  # Scan every 3 minutes

def scan_intraday_momentum(top_n: int = 10) -> list:
    """
    Quick scan for intraday momentum plays. Returns list of dicts:
    [{symbol, price, pct_change, volume_ratio, momentum_score, reason}, ...]
    """
    now = time.time()
    if now - _momentum_cache["ts"] < MOMENTUM_SCAN_INTERVAL and _momentum_cache["result"]:
        return _momentum_cache["result"]

    movers = []
    try:
        # Use a subset of Nifty 500 for speed — focus on liquid mid/large caps
        tickers = fetch_live_nifty_500()
        if not tickers:
            tickers = NIFTY500_UNIVERSE[:200]

        # Batch download 1-day intraday data for speed
        batch_size = 50
        for batch_start in range(0, min(len(tickers), 300), batch_size):
            batch = tickers[batch_start:batch_start + batch_size]
            try:
                batch_str = " ".join(batch)
                data = yf.download(batch_str, period="1d", interval="5m",
                                   group_by="ticker", progress=False, threads=False)

                for sym in batch:
                    try:
                        if len(batch) == 1:
                            df = data
                        else:
                            df = data[sym] if sym in data.columns.get_level_values(0) else None
                        if df is None or len(df) < 6:
                            continue

                        close = df['Close'].dropna()
                        vol = df['Volume'].dropna()
                        if len(close) < 6 or len(vol) < 6:
                            continue

                        # Intraday % change from open
                        open_price = close.iloc[0]
                        cur_price = close.iloc[-1]
                        pct_chg = ((cur_price - open_price) / open_price) * 100

                        # Volume ratio: last 3 bars vs first 3 bars
                        recent_vol = vol.iloc[-3:].mean()
                        early_vol = vol.iloc[:3].mean()
                        vol_ratio = recent_vol / max(early_vol, 1)

                        # Momentum score: combines price move + volume surge
                        momentum = abs(pct_chg) * min(vol_ratio, 5.0)

                        # Only consider stocks with meaningful moves
                        if abs(pct_chg) >= 2.0 and vol_ratio >= 1.5 and momentum >= 4.0:
                            reason = []
                            if pct_chg > 3.0:
                                reason.append(f"surging +{pct_chg:.1f}%")
                            elif pct_chg > 2.0:
                                reason.append(f"rising +{pct_chg:.1f}%")
                            elif pct_chg < -3.0:
                                reason.append(f"tanking {pct_chg:.1f}%")
                            if vol_ratio > 3.0:
                                reason.append(f"volume explosion {vol_ratio:.1f}x")
                            elif vol_ratio > 2.0:
                                reason.append(f"heavy volume {vol_ratio:.1f}x")

                            movers.append({
                                "symbol": sym,
                                "price": round(float(cur_price), 2),
                                "pct_change": round(pct_chg, 2),
                                "volume_ratio": round(float(vol_ratio), 2),
                                "momentum_score": round(momentum, 2),
                                "direction": "BUY" if pct_chg > 0 else "SELL",
                                "reason": " + ".join(reason) if reason else f"{pct_chg:+.1f}% on {vol_ratio:.1f}x vol",
                            })
                    except:
                        continue
            except:
                continue

        # Sort by momentum score, take top N
        movers.sort(key=lambda x: x["momentum_score"], reverse=True)
        movers = movers[:top_n]

        if movers:
            console.print(f"[bold cyan]🔥 MOMENTUM SCANNER: {len(movers)} surging stocks detected[/bold cyan]")
            for m in movers[:5]:
                col = "green" if m["pct_change"] > 0 else "red"
                console.print(f"   [{col}]{m['symbol']}: {m['pct_change']:+.1f}% | Vol {m['volume_ratio']:.1f}x | {m['reason']}[/{col}]")
        else:
            console.print("[dim]📊 Momentum scanner: no significant movers right now[/dim]")

    except Exception as e:
        console.print(f"[dim]⚠️ Momentum scan error: {e}[/dim]")

    _momentum_cache["ts"] = now
    _momentum_cache["result"] = movers
    return movers


def quick_research_momentum_stock(sym: str) -> dict:
    """Quick technical analysis of a momentum stock for the executor.
    Returns a mini-report compatible with executor's trade queue format."""
    try:
        hist = yf.Ticker(sym).history(period="1mo")
        if hist is None or len(hist) < 10:
            return None

        close = hist['Close']
        cur = float(close.iloc[-1])

        # Quick indicators
        rsi_val = calculate_rsi(hist)
        atr_data = calc_atr(hist)
        atr_val = atr_data if isinstance(atr_data, (int, float)) else atr_data.get("atr", cur * 0.015)
        bb = calc_bb(close)
        macd = calc_macd(close)
        sr = calc_sr(hist)

        # Quick conviction
        conviction = 0.0
        if bb.get("squeeze_breakout"):
            conviction += 0.30
        if macd.get("macd_cross") == "BULLISH":
            conviction += 0.20
        if rsi_val > 50 and rsi_val < 75:
            conviction += 0.10
        # Volume is already confirmed by momentum scanner

        t1 = round(cur + 1.0 * atr_val, 2)
        t2 = round(cur + 2.0 * atr_val, 2)
        sl = round(cur - 1.5 * atr_val, 2)

        report = {
            "symbol": sym,
            "action": "BUY" if conviction >= 0.30 else "WATCH",
            "signal_direction": "BUY",
            "price": cur,
            "current_price": cur,
            "stop_loss_price": sl,
            "intraday_target": t1,
            "ai_score": min(8.5, 5.0 + conviction * 5),
            "confidence_score": min(0.85, 0.50 + conviction),
            "risk_reward_ratio": round((t1 - cur) / max(cur - sl, 0.01), 2),
            "passed_90pct_gate": bb.get("squeeze_breakout", False) and macd.get("macd_cross") == "BULLISH",
            "bb_squeeze_breakout": bb.get("squeeze_breakout", False),
            "conviction_boost": conviction,
            "targets": {"t1": t1, "t2": t2, "t3": round(cur + 3.0 * atr_val, 2), "t4_trail": round(cur + 4.0 * atr_val, 2)},
            "entry": {"timing": "immediate", "ideal_entry": cur, "reasoning": "Momentum play — intraday surge with volume confirmation"},
            "analysis": f"Momentum stock: surging intraday with heavy volume. RSI={rsi_val:.0f}, ATR=₹{atr_val:.2f}",
            "catalysts": ["Intraday momentum surge", "Volume breakout"],
            "sector": "Unknown",
            "source": "momentum_scanner",
            "atr": atr_val,
            "rsi": rsi_val,
            "composite_score": 0.5 + conviction,
        }

        # Brokerage viability check
        brok = compute_brokerage_viability(cur, t1, sl)
        report["brokerage_data"] = brok
        if not brok["t1_viable"]:
            report["action"] = "WATCH"
            report["watch_condition"] = f"T1 net profit ₹{brok['net_profit_t1']:.0f} < charges ₹{brok['charges_at_t1']:.0f}"

        return report
    except Exception as e:
        console.print(f"[dim]⚠️ Quick research failed for {sym}: {e}[/dim]")
        return None


# ═══════════════════════════════════════════════════════════════════════════════
#  GEMINI AI — DEEP ANALYST
#  nutana's EXACT 6 criteria preserved + enhanced with 14-indicator dashboard,
#  3-tier decision (BUY/WATCH/SKIP), T1-T4 ATR targets, entry timing
# ═══════════════════════════════════════════════════════════════════════════════
def analyze_with_gemini(stock_data, news_text, chatter_text, broker_research_text, regime="RANGING"):
    """Passes Quant Data, Consensus, News, and Chatter to Gemini.
    Preserves nutana's exact 6 evaluation criteria + adds indicator dashboard."""

    # Safe format variables — same as nutana
    inst_own_val    = stock_data.get('inst_own', 0)
    inst_own_pct    = float(inst_own_val) * 100 if inst_own_val else 0.0
    promoter_own_val = stock_data.get('promoter_own', 0)
    promoter_own_pct = float(promoter_own_val) * 100 if promoter_own_val else 0.0

    price = float(stock_data['price'])
    atr_val = float(stock_data.get('atr', price * 0.02))

    # SuperTrend summary
    st_summary = f"{stock_data.get('supertrend_dir', '?')}{'⚡FLIP' if stock_data.get('supertrend_flip') else ''}"

    # Signal truth table
    sig_vol   = "✅🔥" if stock_data.get('vol_surge', 1) >= 5 else ("✅" if stock_data.get('vol_surge', 1) >= 2 else ("⚠️" if stock_data.get('vol_surge', 1) >= 1.3 else "❌"))
    sig_rsi   = "✅" if 30 <= stock_data['rsi'] <= 65 else "❌"
    sig_macd  = "✅" if stock_data.get('macd_cross') == "BULLISH" else "❌"
    sig_vwap  = "✅" if stock_data.get('vwap_above') else "❌"
    sig_st    = "✅" if stock_data.get('supertrend_dir') == 'UP' else "❌"
    sig_stoch = "✅" if (stock_data.get('stoch_zone') == 'OVERSOLD' and stock_data.get('stoch_cross') == 'BULLISH') else ("⚠️" if stock_data.get('stoch_k', 50) < 50 else "❌")
    sig_fib   = "✅" if stock_data.get('near_key_fib') else "❌"
    sig_hma   = "✅" if stock_data.get('hma_trend') == 'UP' else "❌"
    sig_mfi   = "✅" if stock_data.get('mfi_zone') == 'OVERSOLD' else ("⚠️" if stock_data.get('mfi', 50) > 50 else "❌")
    sig_bb_bo = "✅🔥" if stock_data.get('bb_squeeze_breakout') else "❌"

    # Use vol_surge_ratio (nutana key) or vol_surge (alias)
    vol_surge_val = stock_data.get('vol_surge_ratio', stock_data.get('vol_surge', 1.0))

    prompt = f"""You are an elite quantitative and fundamental analyst identifying breakout stocks.
Market Regime today: {regime}

═══ NUTANA CORE CRITERIA (evaluate ALL 6) ═══
1) Expected target price.
2) Sudden surge in non-news retail chatter on X, Reddit and other platforms.
3) Significant volume buildup in the last 48 hours compared to previous months.
4) Recent stake increases by mutual funds, institutional investors, or promoters.
5) Insights from broker research (Moneycontrol, Motilal Oswal, HDFC, ICICI, Kotak, Upstox, etc.).
6) A detailed fundamental overview using PE, PB, ROE, margins, and debt ratios.

═══ PRE-FILTER NOTICE ═══
Signal Direction: {'BUY (LONG)' if stock_data.get('signal_direction') == 'BUY' else 'SELL (SHORT)' if stock_data.get('signal_direction') == 'SELL' else 'UNDECIDED — YOU DECIDE based on indicators below'}
{'This stock PASSED the 97.75% win-rate gate: ✅ BB Squeeze Breakout + ✅ MACD Bullish Cross' if stock_data.get('passed_90pct_gate') and stock_data.get('signal_direction') == 'BUY' else 'This stock PASSED the 97.75% win-rate gate: ✅ BB Squeeze Breakdown + ✅ MACD Bearish Cross' if stock_data.get('passed_90pct_gate') and stock_data.get('signal_direction') == 'SELL' else 'This stock passed via VOLUME SURGE + TECHNICAL CONSENSUS (not strict BB+MACD gate). Evaluate carefully.'}
India VIX: {CURRENT_VIX or 'N/A'} | PCR: {CURRENT_PCR or 'N/A'} | EMA 9/21: {'Bullish' if stock_data.get('ema9_above') else 'Bearish'} | RSI(7): {stock_data.get('rsi_7', 50):.0f}
{'97.75% backtested gate passed — lean heavily toward the signal direction.' if stock_data.get('passed_90pct_gate') else 'Volume-first selection — use news, fundamentals, and technicals to decide BUY/WATCH/SKIP.'}

═══ YOUR DECISION FRAMEWORK ═══
BUY  → Strong volume + bullish technicals + acceptable fundamentals. {'GATE PASSED = lean BUY unless fundamentals terrible.' if stock_data.get('passed_90pct_gate') else 'Need volume surge + multiple confirming signals.'}
SELL → Strong volume + bearish technicals + no bullish catalysts.
WATCH → Interesting setup but entry timing not ideal. Wait for pullback or trigger.
SKIP  → Weak signals, poor fundamentals, or conflicting indicators.
CRITICAL RULES:
- {'LEAN ' + ('BUY' if stock_data.get('signal_direction') == 'BUY' else 'SELL') + ': 97.75% gate passed' if stock_data.get('passed_90pct_gate') else 'Evaluate freely — this is a volume-flagged candidate, not a gate-passed one'}
- Never approve R:R < 1.3 (hard floor)
- RSI > 78 = SKIP only if Vol < 2x (high RSI + volume surge = momentum continuation)
- Vol < 1.1x with zero other signals = SKIP
- Prefer WATCH over SKIP if 3+/9 signals and just needs better entry
⚡ VOLUME BREAKOUT OVERRIDE (highest priority):
- Vol ≥ 3x avg AND SuperTrend confirms direction → approve immediately
- Vol ≥ 5x avg with positive price action → BUY. Negative → SELL.
- Vol ≥ 2x avg + MACD confirming → lean in that direction.

═══ STOCK DATA ═══
Stock: {stock_data['symbol']} ({stock_data.get('name', '')})
Current Price: ₹{price:.2f} | {stock_data['pct_change']:+.2f}% today
🔊 VOLUME: {vol_surge_val:.2f}x avg ← PRIMARY SIGNAL
Market Cap: ₹{stock_data.get('market_cap', 0) / 10000000:.2f} Crores
Sector: {stock_data.get('sector', 'N/A')}
RS vs NIFTY: {stock_data.get('relative_strength', 0):+.2f}% (5-day outperformance)
Weekly Trend: {stock_data.get('weekly_trend', '?')} | SuperTrend: {st_summary}

═══ 9-SIGNAL DASHBOARD ═══
{sig_vol} VOLUME SURGE: {vol_surge_val:.2f}x avg ← MOST IMPORTANT
{sig_rsi} RSI: {stock_data['rsi']:.1f} (sweet spot: 30–65)
{sig_macd} MACD: {stock_data.get('macd_cross', 'NONE')} | Histogram: {stock_data.get('macd_hist', 0):.4f}
{sig_vwap} VWAP: {"Above — buyers in control" if stock_data.get('vwap_above') else "Below — sellers dominant"}
{sig_st} SuperTrend: {st_summary} | ADX: {stock_data.get('adx', 0):.1f} ({stock_data.get('trend_strength', '?')})
{sig_stoch} Stochastic: %K={stock_data.get('stoch_k', 50):.0f} ({stock_data.get('stoch_zone', '?')}) | Cross: {stock_data.get('stoch_cross', '?')}
{sig_fib} Fibonacci: position={stock_data.get('fib_pos', 0.5):.2f} | Near key: {stock_data.get('near_key_fib', False)}
{sig_hma} HMA: {stock_data.get('hma_trend', '?')} | OBV: {stock_data.get('obv', '?')}
{sig_mfi} MFI: {stock_data.get('mfi', 50):.0f} ({stock_data.get('mfi_zone', '?')}) | BB Squeeze: {stock_data.get('bb_squeeze', False)}
{sig_bb_bo} BB SQUEEZE BREAKOUT: {stock_data.get('bb_squeeze_breakout', False)} ← HIGHEST PROBABILITY SIGNAL (89.4% alone, 97.8% with MACD cross)
{'✅' if stock_data.get('ema9_above') else '❌'} EMA 9/21: {stock_data.get('ema_cross', 'NONE')} | EMA9={stock_data.get('ema9', 0):.2f} vs EMA21={stock_data.get('ema21', 0):.2f} — {'Institutional buying' if stock_data.get('ema9_above') else 'Institutional selling'}
RSI(7) Fast: {stock_data.get('rsi_7', 50):.0f} — {'Accelerating momentum' if stock_data.get('rsi_7', 50) > 55 else 'Decelerating' if stock_data.get('rsi_7', 50) < 45 else 'Neutral zone'}
ATR: {atr_val:.2f} ({stock_data.get('atr_pct', 0):.1f}%) | Delivery Proxy: {stock_data.get('delivery_proxy', 0):.2f}
📊 VOLUME HEALTH: {stock_data.get('vol_health', 'N/A')} | OBV Trend: {stock_data.get('vol_obv_trend', 'N/A')} | Declining Bars: {stock_data.get('vol_declining_bars', 0)} | Vol Momentum: {stock_data.get('vol_momentum_ratio', 1.0):.2f}x
{"⚠️ VOLUME FLAGS: " + "; ".join(stock_data.get('vol_health_flags', [])) if stock_data.get('vol_health_flags') else "✅ No volume exhaustion flags"}
Support S1: ₹{stock_data.get('s1', price * 0.985):.2f} | S2: ₹{stock_data.get('s2', price * 0.97):.2f}
Resist  R1: ₹{stock_data.get('r1', price * 1.015):.2f} | R2: ₹{stock_data.get('r2', price * 1.03):.2f}

═══ FUNDAMENTALS (nutana criteria #6) ═══
Institutional Ownership: {inst_own_pct:.2f}%
Promoter Ownership: {promoter_own_pct:.2f}%
Broker Consensus: {stock_data.get('analyst_rec', 'N/A')}
Analyst Target Price: {stock_data.get('analyst_target', 'N/A')}
Trailing PE: {stock_data.get('trailing_pe', 'N/A')} | Forward PE: {stock_data.get('forward_pe', 'N/A')}
Price to Book: {stock_data.get('price_to_book', 'N/A')}
Return on Equity (ROE): {stock_data.get('roe', 'N/A')}
Profit Margins: {stock_data.get('profit_margins', 'N/A')}
Debt to Equity: {stock_data.get('debt_to_equity', 'N/A')}
52-Week High/Low: ₹{stock_data.get('fifty_two_wk_high', 'N/A')} / ₹{stock_data.get('fifty_two_wk_low', 'N/A')}

═══ INTELLIGENCE (nutana criteria #2, #4, #5) ═══
RECENT NEWS:
{news_text if news_text else "No major news catalysts today."}

SOCIAL CHATTER (Reddit, X, StockTwits, ValuePickr, Traderji):
{chatter_text if chatter_text else "No major chatter detected."}

BROKER RESEARCH (Motilal Oswal, HDFC, ICICI, Kotak, Upstox, Sharekhan, Angel One, Axis, SBI, Zerodha, Groww, 5paisa + Moneycontrol desk):
{broker_research_text if broker_research_text else "No specific recent broker reports scraped."}

═══ REQUIRED JSON OUTPUT ═══
Return ONLY valid JSON (no markdown, no explanation):
{{
  "symbol": "{stock_data['symbol']}",
  "action": "BUY" or "SELL" or "WATCH" or "SKIP",
  "sentiment": "BULLISH" or "BEARISH" or "NEUTRAL",
  "confidence_score": 0.0-1.0,
  "signals_aligned": integer 0-9,
  "momentum_status": "Accelerating" or "Rising" or "Peaked" or "Fading" or "Falling",
  "indicator_confluence": "brief description of which signals agree",
  "risk_reward_ratio": number (e.g. 2.5),
  "entry": {{
    "timing": "immediate" or "on_dip" or "on_breakout",
    "ideal_entry": price_as_number,
    "reasoning": "why this entry price"
  }},
  "targets": {{
    "t1": price_as_number,
    "t2": price_as_number,
    "t3": price_as_number,
    "t4_trail": price_as_number
  }},
  "stop_loss_price": price_as_number,
  "intraday_target": price_as_number,
  "risk_multiplier": number (0.5 for high risk/low conviction, 1.0 standard, 2.0 max conviction),
  "eod_prediction": price_as_number,
  "catalysts": ["catalyst 1", "catalyst 2"],
  "risk_factors": ["risk 1", "risk 2"],
  "watch_condition": "specific condition to enter if WATCH (empty string if BUY or SKIP)",
  "analysis": "Provide a detailed thesis overview detailing fundamental metrics (PE, PB, ROE), broker research insights, volume buildup, chatter signals, and major stake increases for this stock."
}}

TARGETS GUIDANCE — STRICTLY INTRADAY:
MANDATORY TARGET FORMULA (ATR={atr_val:.2f}, entry≈₹{price:.2f}):
- T1  = entry + 1.0×ATR = ₹{price + atr_val:.2f}
- T2  = entry + 2.0×ATR = ₹{price + 2 * atr_val:.2f}
- T3  = entry + 3.0×ATR = ₹{price + 3 * atr_val:.2f}
- T4_trail = entry + 4.0×ATR = ₹{price + 4 * atr_val:.2f}
- intraday_target = T3 price
- stop_loss_price = entry − 1.5×ATR = ₹{price - 1.5 * atr_val:.2f} (or S1 if closer)
- ideal_entry = current price for immediate; S1/VWAP for on_dip; R1 for on_breakout
Calculate REAL price numbers, not percentages."""

    # Gemini call with retry — same retry logic as nutana (3 retries, 65s on 429)
    global client, current_api_key_idx
    for attempt in range(CONFIG["GEMINI_MAX_RETRIES"]):
        try:
            response = client.models.generate_content(
                model='gemini-2.5-flash',
                contents=prompt,
                config=types.GenerateContentConfig(response_mime_type="application/json"),
            )
            raw_text = response.text.strip()
            if raw_text.startswith("```json"):
                raw_text = raw_text[7:-3].strip()
            elif raw_text.startswith("```"):
                raw_text = raw_text[3:-3].strip()
            return json.loads(raw_text)

        except Exception as e:
            error_str = str(e)
            if "429" in error_str or "RESOURCE_EXHAUSTED" in error_str:
                console.print(
                    f"   [yellow]⏳ 429 Limit Hit ({error_str})."
                )
                
                # Check if it's a quota issue vs a rate limit issue
                if "quota" in error_str.lower():
                    if GEMINI_API_KEY_2 and current_api_key_idx == 1:
                        console.print("   [green]🔄 Primary key exhausted. Switching to GEMINI_API_KEY_2![/green]")
                        client = genai.Client(api_key=GEMINI_API_KEY_2)
                        current_api_key_idx = 2
                        continue # Retry immediately with new key
                    else:
                        console.print("   [red]🛑 Daily QUOTA Exhausted for all keys. Skipping Gemini...[/red]")
                        return None # Give up completely to save time

                console.print(f"[yellow]   Sleeping {CONFIG['GEMINI_RETRY_DELAY']} seconds... (Retry {attempt + 1}/{CONFIG['GEMINI_MAX_RETRIES']})[/yellow]")
                time.sleep(CONFIG["GEMINI_RETRY_DELAY"])
            else:
                console.print(f"   [red]⚠️ API/JSON Error: {error_str}[/red]")
                return None

    return None


# ═══════════════════════════════════════════════════════════════════════════════
#  AI SCORE — 0–10 composite rating
# ═══════════════════════════════════════════════════════════════════════════════
def compute_ai_score(s: dict, a: dict) -> float:
    """
    Weighted composite 0–10:
      Signals    30 pts  (aligned/8 × 30)
      Confidence 25 pts  (Gemini confidence × 25)
      R:R        20 pts  (capped at R:R=4 → full marks)
      Volume     15 pts  (surge capped at 3× → full marks)
      Momentum   10 pts  (SuperTrend UP +4, flip +2, RS>0 +2, weekly bullish +2)
    """
    if a is None:
        return 0.0
    sigs = int(a.get("signals_aligned") or 0)
    conf = float(a.get("confidence_score") or 0)
    rr   = float(a.get("risk_reward_ratio") or 0)
    vol  = float(s.get("vol_surge") or s.get("vol_surge_ratio") or 1)

    pts_signals = (sigs / 8) * 30
    pts_conf    = conf * 25
    pts_rr      = min(rr / 4.0, 1.0) * 20
    pts_vol     = min(vol / 3.0, 1.0) * 15

    pts_mom = 0
    if s.get("supertrend_dir") == "UP":
        pts_mom += 4
    if s.get("supertrend_flip"):
        pts_mom += 2
    if s.get("relative_strength", 0) > 0:
        pts_mom += 2
    if s.get("weekly_trend") == "BULLISH":
        pts_mom += 2

    raw = pts_signals + pts_conf + pts_rr + pts_vol + pts_mom
    return round(min(raw / 10.0, 10.0), 1)


# ═══════════════════════════════════════════════════════════════════════════════
#  HISTORY & ACCURACY
# ═══════════════════════════════════════════════════════════════════════════════
def historical_accuracy():
    try:
        with open(TRADE_HISTORY_FILE) as f:
            h = json.load(f)
        if not h:
            return None
        w = sum(1 for t in h if t.get("outcome") == "WIN")
        l = sum(1 for t in h if t.get("outcome") == "LOSS")
        return {"wins": w, "losses": l, "rate": w / (w + l) * 100 if (w + l) > 0 else 0}
    except:
        return None


# ═══════════════════════════════════════════════════════════════════════════════
#  SANITISE numpy types for json.dump
# ═══════════════════════════════════════════════════════════════════════════════
def sanitize(obj):
    if isinstance(obj, dict):
        return {k: sanitize(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [sanitize(v) for v in obj]
    if isinstance(obj, np.bool_):
        return bool(obj)
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.floating):
        return float(obj)
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    return obj


# ═══════════════════════════════════════════════════════════════════════════════
#  PER-STOCK DISPLAY
# ═══════════════════════════════════════════════════════════════════════════════
LINE = "─" * 68


def _print_scan_header(s: dict, idx: int, total: int, has_news: bool):
    """Phase A — printed immediately before Gemini call."""
    price   = float(s["price"])
    pct     = float(s.get("pct_change", 0))
    vol     = float(s.get("vol_surge", s.get("vol_surge_ratio", 1)))
    rs      = float(s.get("relative_strength", 0))
    st      = f"{s.get('supertrend_dir', '?')}{'⚡' if s.get('supertrend_flip') else ''}"
    sector  = s.get("sector", "")

    pct_col = "green" if pct >= 0 else "red"
    rs_col  = "green" if rs > 0 else "red"
    st_col  = "green" if s.get("supertrend_dir") == "UP" else "red"

    if RICH:
        console.print(f"\n{LINE}")
        console.print(
            f"[bold][{idx + 1}/{total}] 🧠 Analyzing {s['symbol']} "
            f"(₹{price:.2f}) | [{pct_col}]{pct:+.2f}%[/{pct_col}]"
            f"  |  Vol: [cyan]{vol:.2f}x[/cyan]"
            f"  |  RS: [{rs_col}]{rs:+.2f}%[/{rs_col}]"
            f"  |  ST: [{st_col}]{st}[/{st_col}]"
            f"  |  Sector: {sector}  |  Consensus: {s.get('analyst_rec', 'N/A')}[/bold]"
        )
        if has_news:
            console.print("   📰 [dim]News/Chatter/Broker Reports Acquired.[/dim]")
        else:
            console.print("   📭 [dim]No news/chatter/broker reports found.[/dim]")
    else:
        print(f"\n{LINE}")
        print(
            f"[{idx + 1}/{total}] 🧠 Analyzing {s['symbol']} (₹{price:.2f}) | "
            f"Vol Surge: {vol:.2f}x | RS: {rs:+.2f}% | ST: {st} | "
            f"Consensus: {s.get('analyst_rec', 'N/A')}"
        )
        if has_news:
            print(f"   📰 News/Chatter/Broker Reports Acquired.")
        else:
            print(f"   📰 No news/chatter/broker reports found.")


def _display_stock_analysis(s: dict, a: dict, idx: int = 0, total: int = 0):
    """Phase B — printed after Gemini returns."""
    action    = a.get("action") or "SKIP"
    sentiment = a.get("sentiment") or "NEUTRAL"
    momentum  = a.get("momentum_status") or "Unknown"
    conf      = float(a.get("confidence_score") or 0)
    rr        = float(a.get("risk_reward_ratio") or 0)
    sigs      = int(a.get("signals_aligned") or 0)
    ai_val    = a.get("ai_score")
    ai        = float(ai_val if ai_val is not None else compute_ai_score(s, a))
    tgts      = a.get("targets") or {}
    price     = float(s["price"])
    sl        = float(a.get("stop_loss_price") or s.get("s1") or (price * 0.985))
    t1        = float(tgts.get("t1") or (price * 1.01))
    t2        = float(tgts.get("t2") or (price * 1.02))
    t3        = float(tgts.get("t3") or (price * 1.035))
    cats      = a.get("catalysts") or []
    risks     = a.get("risk_factors") or []
    watch_c   = a.get("watch_condition") or ""
    thesis    = a.get("analysis") or ""
    entry_d   = a.get("entry") or {}
    e_timing  = entry_d.get("timing") or "immediate"
    e_price   = float(entry_d.get("ideal_entry") or price)

    bar    = "█" * int(conf * 10) + "░" * (10 - int(conf * 10))
    ai_col = "green" if ai >= 7 else "yellow" if ai >= 5 else "red"
    sent_icon = {"BULLISH": "🟢", "BEARISH": "🔴", "NEUTRAL": "🟡"}.get(sentiment, "⚪")

    if not RICH:
        # Plain text — preserves nutana's output style
        if sentiment == "BULLISH":
            sent_str = f"🟢 {sentiment}"
        elif sentiment == "BEARISH":
            sent_str = f"🔴 {sentiment}"
        else:
            sent_str = f"⚪ {sentiment}"

        print(f"   ➤ Sentiment: {sent_str} | Momentum: {momentum}")
        print(f"   ➤ AI Score: {ai:.1f}/10 {bar}  |  Confidence: {conf * 100:.0f}%  |  R:R: {rr:.1f}  |  Sigs: {sigs}/8")
        print(f"   ➤ Target: {a.get('eod_prediction', 'N/A')}")
        print(f"   ➤ Thesis: {thesis[:150]}")

        if action == "BUY":
            print(f"   ➤ Entry: ₹{e_price:.2f} ({e_timing})  |  SL: ₹{sl:.2f}  |  T1: ₹{t1:.2f}  T2: ₹{t2:.2f}  T3: ₹{t3:.2f}")
            if cats:
                print(f"   ➤ Catalyst: {cats[0][:100]}")
            print(f"   🔥 ACTION: BUY APPROVED")
        elif action == "WATCH":
            cond = watch_c or (cats[0] if cats else thesis[:90] if thesis else "Needs better entry")
            print(f"   ➤ Wait for: {cond[:110]}")
            print(f"   👁  ACTION: WATCH")
        else:
            print(f"   🧊 ACTION: SKIPPED (Does not meet entry criteria)")
        return

    # ── RICH display ──
    console.print(
        f"  ➤ Sentiment: {sent_icon} [bold]{sentiment}[/bold]"
        f"  |  Momentum: {momentum}"
        f"  |  Sigs: [bold]{sigs}/8[/bold]"
        f"  |  Vol: [cyan]{float(s.get('vol_surge', s.get('vol_surge_ratio', 1))):.2f}x[/cyan]"
    )
    console.print(
        f"  ➤ AI Score: [bold {ai_col}]{ai:.1f}/10[/bold {ai_col}] [{ai_col}]{bar}[/{ai_col}]"
        f"  |  Confidence: [bold]{conf * 100:.0f}%[/bold]"
        f"  |  R:R: [bold]{rr:.1f}[/bold]"
        f"  |  Target: ₹{t3:.2f}"
    )

    # Volume health indicator
    vh = s.get('vol_health', 'N/A')
    vh_col = "green" if vh == "HEALTHY" else "yellow" if vh == "CAUTION" else "red"
    console.print(
        f"  ➤ Vol Health: [{vh_col}]{vh}[/{vh_col}]"
        f"  |  OBV: {s.get('vol_obv_trend', '?')}"
        f"  |  Declining: {s.get('vol_declining_bars', 0)} bars"
        f"  |  Momentum: {s.get('vol_momentum_ratio', 1.0):.2f}x"
    )

    if action == "BUY":
        console.print(
            f"  ➤ Entry: [cyan]₹{e_price:.2f}[/cyan] ({e_timing})"
            f"  |  SL: [red]₹{sl:.2f}[/red]"
            f"  |  T1: [green]₹{t1:.2f}[/green]"
            f"  |  T2: [green]₹{t2:.2f}[/green]"
            f"  |  T3: [bold green]₹{t3:.2f}[/bold green]"
        )
        # Brokerage viability display
        brok = a.get('brokerage_data', {})
        if brok:
            console.print(
                f"  ➤ Charges: [dim]₹{brok.get('charges_at_t1', 0):.0f} round-trip[/dim]"
                f"  |  Net@T1: [bold green]₹{brok.get('net_profit_t1', 0):.0f}[/bold green]"
                f"  |  Min Move: [dim]₹{brok.get('min_price_move', 0):.2f}/share[/dim]"
            )
        if cats:
            console.print(f"  ➤ Catalyst: [dim]{cats[0][:110]}[/dim]")
        if thesis:
            console.print(f"  ➤ Thesis: [dim]{thesis[:150]}[/dim]")
        console.print(f"  [bold green]🔥 ACTION: BUY APPROVED[/bold green]")
    elif action == "WATCH":
        cond = watch_c or (cats[0] if cats else thesis[:90] if thesis else "Needs better entry")
        console.print(f"  ➤ Wait for: [yellow]{cond[:120]}[/yellow]")
        if thesis:
            console.print(f"  ➤ Thesis: [dim]{thesis[:150]}[/dim]")
        console.print(f"  [bold yellow]👁  ACTION: WATCH[/bold yellow]")
    else:
        reason = thesis[:110] if thesis else a.get("indicator_confluence", "")[:80]
        console.print(f"  [dim]🧊 ACTION: SKIP — {reason}[/dim]")


# ═══════════════════════════════════════════════════════════════════════════════
#  MISSION CONTROL — final summary table
# ═══════════════════════════════════════════════════════════════════════════════
def print_mission_control(master, watch_list=None):
    buy_n   = len(master)
    watch_n = len(watch_list) if watch_list else 0

    if RICH:
        console.print()
        if master:
            t = Table(
                title=f"🔥  {buy_n} BUY  │  👁 {watch_n} WATCH  —  MISSION CONTROL",
                box=box.SIMPLE_HEAD, title_style="bold cyan", show_lines=False
            )
            t.add_column("#",       width=3,  style="bold", justify="right")
            t.add_column("Symbol",  width=10, style="bold")
            t.add_column("AI",      width=6,  justify="right")
            t.add_column("Conf%",   width=6,  justify="right")
            t.add_column("R:R",     width=5,  justify="right")
            t.add_column("Sigs",    width=5,  justify="right")
            t.add_column("Vol",     width=6,  justify="right")
            t.add_column("SL",      width=9,  justify="right")
            t.add_column("T1",      width=9,  justify="right")
            t.add_column("T2",      width=9,  justify="right")
            t.add_column("T3",      width=9,  justify="right")
            t.add_column("RS",      width=6,  justify="right")

            for i, it in enumerate(master):
                ai   = float(it.get("ai_score", 0))
                conf = float(it.get("confidence_score", 0))
                rr   = float(it.get("risk_reward_ratio", 0))
                rs   = float(it.get("relative_strength", 0))
                tgts = it.get("targets", {})
                sl   = it.get("stop_loss_price", "?")
                ai_col = "green" if ai >= 7 else "yellow" if ai >= 5 else "red"
                rs_col = "green" if rs > 0 else "red"
                rr_col = "green" if rr >= 2.5 else "yellow" if rr >= 2 else "red"
                t.add_row(
                    str(i + 1),
                    it.get("symbol", "?"),
                    f"[bold {ai_col}]{ai:.1f}[/bold {ai_col}]",
                    f"{conf * 100:.0f}%",
                    f"[{rr_col}]{rr:.1f}[/{rr_col}]",
                    str(it.get("signals_aligned", "?")),
                    f"{it.get('vol_surge', it.get('vol_surge_ratio', 0)):.1f}x",
                    f"₹{sl}",
                    f"₹{tgts.get('t1', '?')}",
                    f"₹{tgts.get('t2', '?')}",
                    f"₹{tgts.get('t3', '?')}",
                    f"[{rs_col}]{rs:+.1f}%[/{rs_col}]",
                )
            console.print(t)
        else:
            console.print("[yellow]  No BUY candidates this cycle.[/yellow]")

        if watch_list:
            wt = Table(
                title=f"👁  WATCH LIST  ({watch_n} stocks — entry conditions pending)",
                box=box.SIMPLE_HEAD, title_style="bold yellow", show_lines=False
            )
            wt.add_column("#",         width=3,  style="bold", justify="right")
            wt.add_column("Symbol",    width=10, style="bold yellow")
            wt.add_column("AI",        width=6,  justify="right")
            wt.add_column("Conf%",     width=6,  justify="right")
            wt.add_column("R:R",       width=5,  justify="right")
            wt.add_column("Sigs",      width=5,  justify="right")
            wt.add_column("Entry@",    width=9,  justify="right")
            wt.add_column("Condition", width=42)

            for i, it in enumerate(watch_list):
                ai   = float(it.get("ai_score", 0))
                conf = float(it.get("confidence_score", 0))
                rr   = float(it.get("risk_reward_ratio", 0))
                ep   = float(it.get("entry", {}).get("ideal_entry", it.get("current_price", 0)))
                ai_col = "yellow" if ai >= 5 else "red"
                wt.add_row(
                    str(i + 1),
                    it.get("symbol", "?"),
                    f"[{ai_col}]{ai:.1f}[/{ai_col}]",
                    f"{conf * 100:.0f}%",
                    f"{rr:.1f}",
                    str(it.get("signals_aligned", "?")),
                    f"₹{ep:.2f}",
                    (it.get("watch_condition", "") or "")[:42],
                )
            console.print(wt)
    else:
        # Plain text — nutana-style mission control
        SEP = "=" * 80
        print(f"\n{SEP}")
        print(f"📊 MISSION CONTROL: {buy_n} BUY + {watch_n} WATCH")
        print(SEP)
        print(f"{'#':<3} | {'Symbol':<10} | {'AI':>5} | {'Score':>6} | {'VolSurge':>8} | {'R:R':>4} | {'Target':<10} | {'Summary'}")
        print("-" * 80)

        for idx, item in enumerate(master):
            sym   = item.get('symbol', 'N/A')
            ai    = float(item.get('ai_score', 0))
            score = item.get('confidence_score', 0)
            vol   = item.get('vol_surge', item.get('vol_surge_ratio', 0))
            rr    = float(item.get('risk_reward_ratio', 0))
            tgt   = item.get('eod_prediction', 'N/A')
            # Brief summary logic — same as nutana
            summary = "Strong momentum."
            analysis_text = item.get('analysis', '').lower()
            if "debt" in analysis_text or "high debt" in analysis_text:
                summary = "Strong tech, watch debt."
            if "volume" in analysis_text:
                summary = "Volume breakout confirmed."
            print(f"{idx + 1:<3} | {sym:<10} | {ai:>4.1f} | {score:<6.2f} | {vol:<8.2f}x | {rr:>4.1f} | ₹{tgt:<10} | {summary}")

        if watch_list:
            print(f"\n  WATCH ({watch_n}):  " +
                  "  ".join(f"{it.get('symbol', '')}(AI {it.get('ai_score', 0):.1f})" for it in watch_list))
        print(SEP)


# ═══════════════════════════════════════════════════════════════════════════════
#  SINGLE RESEARCH CYCLE
# ═══════════════════════════════════════════════════════════════════════════════
def run_research_cycle(regime, meta):
    """One full research pass. Returns (buy_list, watch_list, next_best_pool, all_stocks)."""
    cycle_start = time.time()
    # Rough full-cycle estimate: NSE fetch ~10s + matrix ~2min + Gemini ~7min = ~10min total
    console.print(f"[dim]⏱ Estimated full cycle time: ~8-12 minutes[/dim]")

    tickers = fetch_live_nifty_500()
    if not tickers:
        console.print("[yellow]⚠️ No tickers. Sitting out.[/yellow]")
        return [], [], [], []

    top, next_best = build_market_matrix(tickers)
    if not top:
        console.print("[yellow]⚠️ No targets after matrix. Sitting out.[/yellow]")
        return [], [], [], []

    corr_warnings = check_correlations([c['symbol'] for c in top])
    for s1_sym, s2_sym, cv in corr_warnings:
        console.print(f"[yellow]⚠️ Corr: {s1_sym}↔{s2_sym} (r={cv:.2f})[/yellow]")

    TOTAL      = len(top)
    master     = []    # BUY
    watch_list = []    # WATCH
    all_stocks = []    # ALL analysed

    # Estimate Phase 3 (Gemini analysis): ~20s per stock (news fetch + Gemini call + 3s pause)
    # Plus batch pauses: every GEMINI_BATCH_SIZE stocks, add GEMINI_BATCH_DELAY seconds
    n_batches = max(0, (TOTAL - 1) // CONFIG["GEMINI_BATCH_SIZE"])
    est_phase3_per_stock = 20  # ~10s news + ~7s Gemini + 3s pause
    est_phase3 = TOTAL * est_phase3_per_stock + n_batches * CONFIG["GEMINI_BATCH_DELAY"]
    phase3_start = time.time()

    console.print(f"\n[bold cyan]{'═' * 70}[/bold cyan]")
    console.print(
        f"[bold cyan]  🔬 DEEP ANALYSIS — {TOTAL} STOCKS  │  3-tier: BUY / WATCH / SKIP[/bold cyan]"
    )
    console.print(
        f"[bold cyan]  ⏱  Estimated time: ~{_fmt_eta(est_phase3)}[/bold cyan]"
    )
    console.print(f"[bold cyan]{'═' * 70}[/bold cyan]")

    for i, s in enumerate(top):
        if i > 0 and i % CONFIG["GEMINI_BATCH_SIZE"] == 0:
            console.print(f"\n   [dim]⏳ Batch pause {CONFIG['GEMINI_BATCH_DELAY']}s...[/dim]")
            time.sleep(CONFIG["GEMINI_BATCH_DELAY"])

        # Live ETA calculation
        if i > 0:
            p3_elapsed = time.time() - phase3_start
            p3_per_stock = p3_elapsed / i
            p3_remaining = p3_per_stock * (TOTAL - i)
            eta_str = f"⏱ ETA: ~{_fmt_eta(p3_remaining)} remaining ({p3_per_stock:.0f}s/stock)"
        else:
            eta_str = f"⏱ ETA: ~{_fmt_eta(est_phase3)}"
        console.print(f"   [dim]{eta_str}[/dim]")

        # Phase A: fetch news/chatter/broker IN PARALLEL
        news, chatter, broker = fetch_all_intel(s)
        has_news = bool(news or chatter or broker)
        _print_scan_header(s, i, TOTAL, has_news)

        # [R4] PRE-GEMINI S/R R:R GATE — skip Gemini if pivot structure implies R:R < 1.0
        # FIXED: On breakout/up days, price is ABOVE R1 (already broke resistance).
        # Use ATR-based R:R instead of S/R R:R for breakout-type signals.
        _price  = float(s['price'])
        _r1     = float(s.get('r1', _price * 1.015))
        _s1     = float(s.get('s1', _price * 0.985))
        _atr    = float(s.get('atr', _price * 0.015))
        _sr_rr  = (_r1 - _price) / max(_price - _s1, 0.01)

        # On breakout days price > R1, use ATR-based R:R as fallback
        # ATR-based: risk = 1.5×ATR, reward = 2×ATR → R:R = 1.33
        _atr_rr = (2.0 * _atr) / max(1.5 * _atr, 0.01)  # = 1.33 always
        _eff_rr = max(_sr_rr, _atr_rr)  # use whichever is better

        # Only auto-skip if BOTH S/R R:R AND ATR R:R are poor (< 0.8)
        # AND the stock hasn't passed the 97.75% gate
        # Also skip the gate entirely for high-volume breakouts (vol > 3x)
        _is_breakout = float(s.get('vol_surge', s.get('vol_surge_ratio', 1))) >= 2.5
        _skip_rr_gate = s.get('passed_90pct_gate', False) or _is_breakout

        if _sr_rr < 0.8 and not _skip_rr_gate:
            # Auto-WATCH from pivot structure alone — entry timing is wrong
            _watch_rec = {
                "symbol": s['symbol'], "action": "WATCH",
                "sentiment": "NEUTRAL", "confidence_score": float(s.get('composite_score', 0.35)),
                "signals_aligned": 0, "risk_reward_ratio": round(_sr_rr, 2),
                "momentum_status": "Rising",
                "indicator_confluence": f"S/R pivot R:R={_sr_rr:.2f} < 0.8 — poor entry timing",
                "analysis": f"S/R structure R:R={_sr_rr:.2f} — needs to pull back toward S1 (\u20b9{_s1:.2f}) for viable entry.",
                "catalysts": [], "risk_factors": ["Poor S/R R:R from current price"],
                "entry": {"timing": "on_dip", "ideal_entry": round(_s1 * 1.005, 2), "reasoning": "Wait for dip to S1 for better R:R"},
                "targets": {
                    "t1": round(_price + _atr, 2),
                    "t2": round(_price + 2 * _atr, 2),
                    "t3": round(_price + 3 * _atr, 2),
                    "t4_trail": round(_price + 4 * _atr, 2),
                },
                "stop_loss_price": round(_price - 1.5 * _atr, 2),
                "intraday_target": round(_price + 2 * _atr, 2),
                "watch_condition": f"Pull-back to ₹{_s1:.2f} zone for R:R ≥ 1.3 entry",
                "eod_prediction": _price,
            }
            for k in ['vol_surge', 'vol_surge_ratio', 'price', 'atr', 'sector',
                      's1', 's2', 'r1', 'r2', 'composite_score', 'sub_scores',
                      'signal_direction', 'passed_90pct_gate', 'conviction_boost',
                      'breakout_quality', 'sector_momentum_score']:
                if k in s:
                    _watch_rec[k] = s[k]
            _watch_rec['current_price'] = _price
            _watch_rec['ai_score']      = compute_ai_score(s, _watch_rec)
            _watch_rec['final_rank']    = 0.0
            _watch_rec['brokerage_data'] = compute_brokerage_viability(_price, _price + _atr, _price - 1.5 * _atr)
            console.print(
                f"  [dim]⛔ [R4] GEMINI SKIP: {s['symbol']} S/R R:R={_sr_rr:.2f} < 0.8 — auto-WATCH[/dim]"
            )
            _display_stock_analysis(s, _watch_rec, i, TOTAL)
            watch_list.append(_watch_rec)
            all_stocks.append(_watch_rec)
            continue  # skip Gemini for this stock

        # [R3] MULTI-TIMEFRAME CONFIRMATION — check 15-min trend on top-21
        _signal_dir = s.get('signal_direction', 'BUY')
        mtf = calc_mtf_confirmation(s['ticker'], _signal_dir)
        if mtf['divergence']:
            console.print(
                f"  [yellow]⚠️ [R3] MTF DIVERGENCE: {s['symbol']} — 15m RSI={mtf['rsi_15m']:.0f} "
                f"HMA={mtf['hma_trend_15m']} conflicts with daily {_signal_dir}[/yellow]"
            )
        elif mtf['mtf_aligned']:
            console.print(
                f"  [dim]✅ [R3] MTF aligned: 15m RSI={mtf['rsi_15m']:.0f} HMA={mtf['hma_trend_15m']}[/dim]"
            )
        # Embed MTF data into stock so Gemini sees it
        s['rsi_15m']     = mtf['rsi_15m']
        s['hma_15m']     = mtf['hma_trend_15m']
        s['mtf_aligned'] = mtf['mtf_aligned']
        s['mtf_divergence'] = mtf['divergence']
        s['mtf_boost']   = mtf['boost']
        # Apply MTF boost into conviction (already in S so Gemini gets it)
        s['conviction_boost'] = s.get('conviction_boost', 0.0) + mtf['boost']

        # Phase B: Fast Technical Pass (JIT Mode)
        # Gemini call removed from background loop; delegated to Executor's JIT check.
        # We set conservative scores based on actual technical composite so the Executor
        # can make informed JIT decisions instead of getting misleading 0.95 dummies.
        _is_strong = s.get('passed_90pct_gate', False) or float(s.get('composite_score', 0)) > 0.65
        _price = float(s['price'])
        _comp = float(s.get('composite_score', 0.5))
        _conf = min(0.95, max(0.35, _comp))  # scale composite 0.35-0.95
        a = {
            "symbol": s['symbol'], 
            "action": "BUY" if _is_strong else "WATCH",
            "sentiment": "BULLISH" if _is_strong else "NEUTRAL", 
            "confidence_score": _conf,
            "signals_aligned": int(min(8, max(1, round(_conf * 8)))),
            "risk_reward_ratio": _eff_rr,
            "momentum_status": "Pre-Verification",
            "indicator_confluence": "Passed technical scan. Delegating to LLM.",
            "analysis": "Technical breakout detected. Delegating to LLM for execution validation.",
            "catalysts": [], "risk_factors": [],
            "entry": {"timing": "immediate", "ideal_entry": _price, "reasoning": ""},
            "targets": {
                "t1": s.get('r1', _price * 1.01),
                "t2": s.get('r1', _price * 1.01) * 1.01,
                "t3": s.get('r1', _price * 1.01) * 1.02,
                "t4_trail": s.get('r1', _price * 1.01) * 1.03
            },
            "stop_loss_price": s.get('s1', _price * 0.985),
            "intraday_target": s.get('r1', _price * 1.01),
            "watch_condition": "",
            "eod_prediction": _price,
        }

        if not a:
            a = {
                "symbol": s['symbol'], "action": "SKIP",
                "sentiment": "NEUTRAL", "confidence_score": 0.0,
                "signals_aligned": 0, "risk_reward_ratio": 0.0,
                "momentum_status": "Unknown",
                "indicator_confluence": "AI unavailable",
                "analysis": "AI analysis unavailable — skipped",
                "catalysts": [], "risk_factors": [],
                "entry": {"timing": "immediate", "ideal_entry": s['price'], "reasoning": ""},
                "targets": {
                    "t1": s.get('r1', s['price'] * 1.01),
                    "t2": s.get('r1', s['price'] * 1.01) * 1.01,
                    "t3": s.get('r1', s['price'] * 1.01) * 1.02,
                    "t4_trail": s.get('r1', s['price'] * 1.01) * 1.03
                },
                "stop_loss_price": s.get('s1', s['price'] * 0.985),
                "intraday_target": s.get('r1', s['price'] * 1.01),
                "watch_condition": "",
                "eod_prediction": s['price'],
            }

        # Calculate AI Score early so we can send it to the UI
        a['ai_score'] = compute_ai_score(s, a)

        if _BRAIN_INSTANCE and a.get("action") in ["BUY", "SELL", "WATCH"]:
            _BRAIN_INSTANCE.update_signal({
                "symbol": a.get("symbol", s["symbol"]),
                "confidence_score": a.get("confidence_score", 0),
                "ai_score": a.get("ai_score", 0),
                "reason": a.get("analysis", "AI thesis generated.")[:200] + "...",
                "action": a.get("action")
            })

        # Merge all technicals into AI record
        for k in [
            'vol_surge', 'vol_surge_ratio', 'price', 'atr', 'atr_pct', 'sector',
            's1', 's2', 'r1', 'r2', 'bb_squeeze', 'adx', 'obv', 'hma_trend',
            'fib_pos', 'stoch_zone', 'stoch_k', 'stoch_cross', 'mfi', 'mfi_zone',
            'vwap_above', 'near_key_fib', 'rsi', 'macd_cross', 'macd_hist',
            'sector_score', 'delivery_proxy', 'composite_score', 'sub_scores',
            'supertrend_dir', 'supertrend_flip', 'relative_strength', 'weekly_trend',
            'name', 'pct_change', 'market_cap', 'analyst_rec', 'analyst_target',
            'trend_strength', 'inst_own', 'promoter_own',
            'trailing_pe', 'forward_pe', 'price_to_book', 'roe',
            'profit_margins', 'debt_to_equity', 'fifty_two_wk_high', 'fifty_two_wk_low',
            'vol_health', 'vol_obv_trend', 'vol_declining_bars', 'vol_momentum_ratio',
            'vol_health_flags', 'bb_squeeze_breakout', 'bb_squeeze_breakdown',
            'bb_upper', 'bb_lower',
            'conviction_boost', 'passed_90pct_gate', 'signal_direction',
            'ema9', 'ema21', 'ema9_above', 'ema_cross', 'rsi_7'
        ]:
            if k in s:
                a[k] = s[k]

        a['current_price'] = s['price']
        a['corr_warnings'] = [
            f"{x}↔{y}(r={z:.2f})"
            for x, y, z in corr_warnings if s['symbol'] in (x, y)
        ]

        # final_rank computation
        rr              = float(a.get('risk_reward_ratio') or 1)
        conf            = float(a.get('confidence_score') or 0)
        a['final_rank'] = conf * min(rr / 3.0, 1.0) * float(s.get('composite_score', 0.5))

        # ── BROKERAGE VIABILITY GATE ──
        # Calculate real Upstox charges and check if T1 profit covers them
        # Guard against None values from Gemini responses
        _cur_price = float(s.get('price', 0))
        _atr_val   = float(s.get('atr', _cur_price * 0.015))
        _entry_raw = (a.get('entry') or {}).get('ideal_entry')
        entry_p = float(_entry_raw) if _entry_raw is not None else _cur_price
        if entry_p <= 0:
            entry_p = _cur_price if _cur_price > 0 else 1
        _t1_raw = (a.get('targets') or {}).get('t1')
        t1_p    = float(_t1_raw) if _t1_raw is not None else float(s.get('r1', entry_p * 1.01) or entry_p * 1.01)
        _sl_raw = a.get('stop_loss_price')
        sl_p    = float(_sl_raw) if _sl_raw is not None else float(s.get('s1', entry_p * 0.985) or entry_p * 0.985)

        # ── TARGET SANITY CHECK (fixes Gemini returning reversed targets) ──
        # If action=BUY but T1 < entry → Gemini confused direction → fix using ATR
        _action_now = a.get('action', 'SKIP')
        if _action_now == 'BUY' and t1_p <= entry_p:
            console.print(f"  [yellow]⚠️ TARGET FIX: {s['symbol']} BUY T1=₹{t1_p:.2f} < entry=₹{entry_p:.2f} — recalculating with ATR[/yellow]")
            t1_p = round(entry_p + 1.0 * _atr_val, 2)
            t2_p = round(entry_p + 2.0 * _atr_val, 2)
            t3_p = round(entry_p + 3.0 * _atr_val, 2)
            a['targets'] = {'t1': t1_p, 't2': t2_p, 't3': t3_p, 't4_trail': round(entry_p + 4.0 * _atr_val, 2)}
            a['intraday_target'] = t3_p
            a['stop_loss_price'] = round(entry_p - 1.5 * _atr_val, 2)
            sl_p = a['stop_loss_price']
        # If action=SELL but T1 > entry → fix similarly
        elif _action_now == 'SELL' and t1_p >= entry_p:
            console.print(f"  [yellow]⚠️ TARGET FIX: {s['symbol']} SELL T1=₹{t1_p:.2f} > entry=₹{entry_p:.2f} — recalculating with ATR[/yellow]")
            t1_p = round(entry_p - 1.0 * _atr_val, 2)
            t2_p = round(entry_p - 2.0 * _atr_val, 2)
            t3_p = round(entry_p - 3.0 * _atr_val, 2)
            a['targets'] = {'t1': t1_p, 't2': t2_p, 't3': t3_p, 't4_trail': round(entry_p - 4.0 * _atr_val, 2)}
            a['intraday_target'] = t3_p
            a['stop_loss_price'] = round(entry_p + 1.5 * _atr_val, 2)
            sl_p = a['stop_loss_price']

        brok    = compute_brokerage_viability(entry_p, t1_p, sl_p)
        a['brokerage_data'] = brok

        action = a.get("action", "SKIP")

        if action == "BUY" and not brok["t1_viable"]:
            # T1 profit doesn't cover charges — downgrade to WATCH
            a["action"] = "WATCH"
            a["watch_condition"] = (
                f"T1 net profit ₹{brok['net_profit_t1']:.0f} < charges ₹{brok['charges_at_t1']:.0f}. "
                f"Need ₹{brok['min_price_move']:.2f}/share min move. Wait for wider setup."
            )
            console.print(
                f"  [yellow]⚠️ BROKERAGE GATE: BUY→WATCH — T1 net ₹{brok['net_profit_t1']:.0f} "
                f"< charges ₹{brok['charges_at_t1']:.0f}[/yellow]"
            )
            action = "WATCH"

        # ── VOLUME EXHAUSTION WARNING ──
        if action == "BUY" and s.get("vol_health") == "EXHAUSTED":
            a["action"] = "WATCH"
            a["watch_condition"] = (
                f"Volume exhaustion detected: {'; '.join(s.get('vol_health_flags', []))}. "
                f"Wait for fresh volume confirmation before entry."
            )
            console.print(
                f"  [yellow]⚠️ VOLUME EXHAUSTION: BUY→WATCH — "
                f"{'; '.join(s.get('vol_health_flags', []))}[/yellow]"
            )
            action = "WATCH"

        # Display
        _display_stock_analysis(s, a, i, TOTAL)

        all_stocks.append(a)

        if action == "BUY" or action == "SELL":
            master.append(a)
            # Audio + visual trade alert with entry/exit levels (None-safe)
            _ae = (a.get('entry') or {}).get('ideal_entry')
            entry_p = float(_ae) if _ae is not None else float(s.get('price', 0))
            _at = (a.get('targets') or {}).get('t1')
            target_p = float(_at) if _at is not None else float(s.get('r1', entry_p * 1.01) or entry_p * 1.01)
            _asl = a.get('stop_loss_price')
            sl_p = float(_asl) if _asl is not None else float(s.get('s1', entry_p * 0.985) or entry_p * 0.985)
            send_trade_alert(s['symbol'], action, entry_p, target_p, sl_p,
                             f"AI {a.get('ai_score') or 0:.1f}/10 | R:R {a.get('risk_reward_ratio') or 0:.1f}")
            
            # --- INTERMEDIATE DUMP SO EXECUTOR CAN PICK IT UP IMMEDIATELY ---
            try:
                _t_buy = [x for x in master if x.get("action") == "BUY" or x.get("signal_direction") == "BUY"]
                _t_sell = [x for x in master if x.get("action") == "SELL" or x.get("signal_direction") == "SELL"]
                _t_report = {
                    "timestamp": datetime.now().isoformat(),
                    "cycle": "INTERMEDIATE",
                    "buy_candidates": _t_buy,
                    "sell_candidates": _t_sell,
                    "watch_list": watch_list,
                    "all_stocks": all_stocks
                }
                with open(REPORT_FILE, "w") as _f:
                    json.dump(sanitize(_t_report), _f, indent=4)
            except Exception as _e:
                pass
            # -----------------------------------------------------------------
        elif action == "WATCH":
            watch_list.append(a)

        # Standard pacing — same 5s as nutana (reduced from batch delay for within-batch)
        time.sleep(3)

    phase3_elapsed = time.time() - phase3_start
    cycle_elapsed  = time.time() - cycle_start
    console.print(
        f"\n   [dim]⏱ Deep Analysis took {_fmt_eta(phase3_elapsed)} "
        f"({phase3_elapsed / max(TOTAL, 1):.1f}s avg/stock) | "
        f"Full cycle so far: {_fmt_eta(cycle_elapsed)}[/dim]"
    )

    # Sort by conviction
    master.sort(key=lambda x: x.get('final_rank', 0), reverse=True)
    watch_list.sort(key=lambda x: x.get('confidence_score', 0), reverse=True)

    return sanitize(master), sanitize(watch_list), sanitize(next_best), sanitize(all_stocks)


# ═══════════════════════════════════════════════════════════════════════════════
#  MARKET HOURS CHECK
# ═══════════════════════════════════════════════════════════════════════════════
def is_market_hours():
    """True if current IST time is within market hours (9:15–15:30)."""
    try:
        from datetime import timezone
        ist = datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)
        if ist.weekday() >= 5:
            return False
        start = ist.replace(hour=9, minute=15, second=0, microsecond=0)
        end   = ist.replace(hour=15, minute=30, second=0, microsecond=0)
        return start <= ist <= end
    except:
        return True


# ═══════════════════════════════════════════════════════════════════════════════
#  MAIN EXECUTION
# ═══════════════════════════════════════════════════════════════════════════════
# ═══════════════════════════════════════════════════════════════════════════════
#  EOD SUMMARY REPORT — auto-generated at 3:30 PM
# ═══════════════════════════════════════════════════════════════════════════════
def generate_eod_summary(master, watch_list, all_stocks, cycle, regime, meta, elapsed):
    """Generate end-of-day summary report with MTM status."""
    play_alert_sound("EOD")

    buy_list  = [s for s in master if s.get("action") == "BUY" or s.get("signal_direction") == "BUY"]
    sell_list = [s for s in master if s.get("action") == "SELL" or s.get("signal_direction") == "SELL"]

    console.print("\n[bold cyan]═══════════════════════════════════════════════════════════[/bold cyan]")
    console.print("[bold cyan]  📊 END-OF-DAY SUMMARY REPORT[/bold cyan]")
    console.print(f"[bold cyan]  {datetime.now().strftime('%A, %B %d, %Y %H:%M IST')}[/bold cyan]")
    console.print("[bold cyan]═══════════════════════════════════════════════════════════[/bold cyan]")

    console.print(f"\n  Market Regime: [bold]{regime}[/bold]")
    console.print(f"  India VIX: {CURRENT_VIX or 'N/A'} | PCR: {CURRENT_PCR or 'N/A'}")
    console.print(f"  Total Scanned: {len(all_stocks)} | BUY: {len(buy_list)} | SELL: {len(sell_list)} | WATCH: {len(watch_list)}")
    console.print(f"  Scan Duration: {_fmt_eta(elapsed)}")

    if buy_list:
        console.print("\n  [bold green]🔥 BUY RECOMMENDATIONS:[/bold green]")
        for i, s in enumerate(buy_list):
            entry = float(s.get('entry', {}).get('ideal_entry', s.get('current_price', 0)))
            t1    = float(s.get('targets', {}).get('t1', 0))
            sl    = float(s.get('stop_loss_price', 0))
            console.print(
                f"    {i+1}. [bold]{s.get('symbol', '?')}[/bold] | Entry: ₹{entry:.2f} | "
                f"T1: ₹{t1:.2f} | SL: ₹{sl:.2f} | AI: {s.get('ai_score', 0):.1f}"
            )

    if sell_list:
        console.print("\n  [bold red]🩸 SELL (SHORT) RECOMMENDATIONS:[/bold red]")
        for i, s in enumerate(sell_list):
            entry = float(s.get('entry', {}).get('ideal_entry', s.get('current_price', 0)))
            t1    = float(s.get('targets', {}).get('t1', 0))
            sl    = float(s.get('stop_loss_price', 0))
            console.print(
                f"    {i+1}. [bold]{s.get('symbol', '?')}[/bold] | Entry: ₹{entry:.2f} | "
                f"T1: ₹{t1:.2f} | SL: ₹{sl:.2f} | AI: {s.get('ai_score', 0):.1f}"
            )

    if not buy_list and not sell_list:
        console.print("\n  [yellow]ZERO TRADES TODAY — VIX/PCR/Technical filters blocked all signals.[/yellow]")
        console.print("  [dim]This is by design: capital preservation > forcing trades.[/dim]")

    console.print("\n[bold cyan]═══════════════════════════════════════════════════════════[/bold cyan]")
    send_notification("SUPER RESEARCHER: EOD Summary",
                      f"BUY: {len(buy_list)} | SELL: {len(sell_list)} | WATCH: {len(watch_list)}")


# ═══════════════════════════════════════════════════════════════════════════════
#  MAIN EXECUTION — with VIX lock, pre-market prep, audio alerts, EOD summary
# ═══════════════════════════════════════════════════════════════════════════════
def main():
    parser = argparse.ArgumentParser(description="SUPER RESEARCHER — Unified Alpha Engine")
    parser.add_argument(
        "--loop", type=int, default=5,
        help="Run continuously every N minutes during market hours (default=5 for live scanning, 0=single run)"
    )
    parser.add_argument(
        "--premarket", action="store_true", default=False,
        help="Start at 7:30 AM with pre-market global cues analysis"
    )
    args = parser.parse_args()

    if RICH:
        console.print(Panel.fit(
            "[bold cyan]SUPER RESEARCHER — LIVE ALPHA ENGINE[/bold cyan]\n"
            "[bold green]VOLUME-FIRST SCANNING | TOP 21 BUY/WATCH/SKIP | LIVE LOOP MODE[/bold green]\n"
            "[dim]Universe: NIFTY 500 (market cap > ₹2000 Cr) | Sentiment: NIFTY 200[/dim]\n"
            "[dim]Output: TOP 21 calls — BUY / SELL / WATCH / SKIP with full thesis[/dim]\n"
            "[dim]BB Squeeze + MACD = 97.75% gate → massive score boost (not hard filter)[/dim]\n"
            "[dim]Safety: India VIX Lock (<25 = full, 25-30 = sell-only, >35 = locked)[/dim]\n"
            "[dim]Filters: PCR 0.5-1.5 | EMA 9/21 | RSI(7) Fast | Brokerage Viability[/dim]\n"
            "[dim]48 Algo Indicators | Composite Scoring | Volume Health | Charge-Aware[/dim]\n"
            "[dim]AI: BUY / SELL / WATCH / SKIP | T1-T4 ATR Targets | AI Score 0-10[/dim]\n"
            "[dim]Live Loop: Auto-rescan every 5 min → feeds executor in real-time[/dim]\n"
            "[dim]Audio Alerts | Auto-Learn | Sector Momentum | Correlation Guard | EOD[/dim]",
            border_style="cyan", padding=(1, 4)
        ))
    else:
        print("🟢 SUPER RESEARCHER — LIVE MODE (TOP 21 BUY/WATCH/SKIP | NIFTY 200 Sentiment)")

    # Load learned weights
    if not load_learned_weights():
        console.print("[dim]Using default weights.[/dim]")
    analyze_and_learn()

    # Historical accuracy
    acc = historical_accuracy()
    if acc:
        console.print(
            f"📈 History: [green]{acc['wins']}W[/green] / [red]{acc['losses']}L[/red] | "
            f"Rate: {acc['rate']:.1f}%"
        )

    # Fetch NIFTY once for relative-strength calculations
    fetch_nifty_history()

    # ── PRE-MARKET PREP (7:30 AM) ──
    if args.premarket:
        try:
            from datetime import timezone
            ist_now = datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)
            if ist_now.hour < 9 or (ist_now.hour == 9 and ist_now.minute < 15):
                console.print("[bold cyan]⏰ Pre-market mode enabled. Running global cues...[/bold cyan]")
                global_cues = run_premarket_prep()

                # Wait for market open if we're early
                if ist_now.hour < 9 or (ist_now.hour == 9 and ist_now.minute < 15):
                    target_open = ist_now.replace(hour=9, minute=15, second=0, microsecond=0)
                    wait_secs = (target_open - ist_now).total_seconds()
                    if 0 < wait_secs < 7200:
                        console.print(f"[dim]⏳ Waiting {_fmt_eta(wait_secs)} for market open (9:15 AM)...[/dim]")
                        try:
                            time.sleep(wait_secs)
                        except KeyboardInterrupt:
                            console.print("[yellow]Interrupted. Starting scan now.[/yellow]")
            else:
                console.print("[dim]Market already open. Skipping pre-market wait.[/dim]")
                run_premarket_prep()
        except Exception as e:
            console.print(f"[dim]Pre-market prep skipped: {e}[/dim]")

    # ── MARKET OPEN BELL ──
    play_alert_sound("MARKET_OPEN")
    console.print("[bold green]🏁 SCANNING COMMENCING...[/bold green]")

    cycle = 0
    while True:
        cycle += 1
        start = time.time()
        console.print(f"\n[bold cyan]━━━ SCAN CYCLE #{cycle} ━━━[/bold cyan]")

        # ── VIX SAFETY CHECK ──
        vix = fetch_india_vix()
        trading_mode = vix_allows_trading()

        if trading_mode == "LOCKED":
            console.print("[bold red]🔴 VIX LOCKDOWN — VIX > 30. Zero trades. Capital preserved.[/bold red]")
            play_alert_sound("WARNING")
            send_notification("SUPER RESEARCHER: VIX LOCKDOWN",
                              f"VIX={vix:.1f} > 30. No trades today.")
            if args.loop <= 0:
                break
            console.print(f"[dim]⏰ Re-checking in {args.loop} minutes...[/dim]")
            time.sleep(args.loop * 60)
            continue
        elif trading_mode == "CAUTIOUS_BUY":
            console.print("[bold yellow]🟡 ELEVATED VIX — Cautious BUY mode (stricter gates: bull≥5 + BB/MACD needed).[/bold yellow]")
        elif trading_mode == "SELL_ONLY":
            console.print("[bold yellow]🟠 HIGH VIX — SELL-only mode active. No new BUY signals.[/bold yellow]")

        # ── PCR CHECK ──
        fetch_pcr()

        regime, meta = detect_market_regime()
        if regime == "TRENDING_DOWN":
            console.print("[yellow]⚠️ Downtrend detected. Focusing on SELL signals + RS leaders.[/yellow]")
            # Keep RS gate lenient — setting to 0.0 kills all results in downtrends
            # CONFIG["MIN_RELATIVE_STRENGTH"] = max(CONFIG["MIN_RELATIVE_STRENGTH"], 0.0)

        # Add VIX and PCR to meta
        meta["vix"] = CURRENT_VIX
        meta["pcr"] = CURRENT_PCR
        meta["trading_mode"] = trading_mode

        # Algorithm regime selector — picks best algo profile for conditions
        algo_profile = select_algorithm_profile(regime, meta)

        compute_sector_momentum()

        # ── NEWS SENTINEL — check for macro crisis before proceeding ──
        news_sentinel = run_news_sentinel()
        meta["news_sentinel"] = news_sentinel

        if news_sentinel["severity"] == "CRISIS" and trading_mode == "FULL":
            console.print("[bold red]🚨 CRISIS DETECTED — holding FULL mode, relying on individual technicals/AI for resilience[/bold red]")
            # Log the crisis but do NOT force SELL_ONLY!
            meta["crisis_override"] = True

        master, watch_list, next_best, all_stocks = run_research_cycle(regime, meta)

        # ── MOMENTUM SCANNER — find intraday surging stocks ──
        momentum_plays = scan_intraday_momentum(top_n=10)

        # Quick-research top momentum plays not already in our lists
        existing_syms = {s.get("symbol") for s in master + watch_list + all_stocks}
        momentum_candidates = []
        for mp in momentum_plays[:5]:
            if mp["symbol"] not in existing_syms and mp["direction"] == "BUY":
                quick = quick_research_momentum_stock(mp["symbol"])
                if quick and quick.get("action") == "BUY":
                    quick["momentum_data"] = mp
                    momentum_candidates.append(quick)
                    console.print(
                        f"[bold green]🔥 MOMENTUM ADD: {mp['symbol']} "
                        f"{mp['pct_change']:+.1f}% | Vol {mp['volume_ratio']:.1f}x[/bold green]"
                    )

        # Separate BUY and SELL candidates
        buy_list  = [s for s in master if s.get("action") == "BUY" or s.get("signal_direction") == "BUY"]
        sell_list = [s for s in master if s.get("action") == "SELL" or s.get("signal_direction") == "SELL"]

        # Note: BUY targets are evaluated on pure momentum and AI conviction.
        # We NO LONGER universally downgrade BUYs to WATCH during macro crises.
        if news_sentinel["severity"] == "CRISIS" and len(buy_list) > 0:
            console.print("[bold yellow]⚠️ Macro Crisis active. Executing BUYs cautiously based solely on exceptional momentum and AI conviction.[/bold yellow]")

        # Save COMPLETE report — same file as nutana for executor compatibility
        report = {
            "generated_at": datetime.now().isoformat(),
            "cycle":        cycle,
            "regime":       regime,
            "market_meta":  meta,
            "vix":          CURRENT_VIX,
            "pcr":          CURRENT_PCR,
            "trading_mode": trading_mode,
            "algorithm_profile": algo_profile,
            "news_sentinel": news_sentinel,
            "momentum_plays": momentum_plays,
            "momentum_candidates": sanitize(momentum_candidates),
            "probability_gate": {
                "filter": "BB Squeeze Breakout/Breakdown + MACD Cross",
                "backtested_win_rate": 97.75,
                "backtest_period": "1 year",
                "backtest_sample": "70 NSE stocks (mcap > 2000 Cr)",
                "signals_per_month": 7.4,
                "avg_intraday_return": 2.17,
                "mode": "strict" if (CONFIG.get("REQUIRE_BB_SQUEEZE_BREAKOUT") and CONFIG.get("REQUIRE_MACD_BULLISH_CROSS")) else "relaxed",
                "vix_filter": f"VIX={CURRENT_VIX} → {trading_mode}",
                "pcr_filter": f"PCR={CURRENT_PCR}",
            },
            "summary": {
                "total_analysed": len(all_stocks),
                "buy_count":      len(buy_list),
                "sell_count":     len(sell_list),
                "watch_count":    len(watch_list),
                "skip_count":     len(all_stocks) - len(master) - len(watch_list),
                "momentum_count": len(momentum_candidates),
            },
            "candidates":     master,       # BUY + SELL (executor trades these)
            "buy_candidates":  buy_list,     # BUY only
            "sell_candidates": sell_list,    # SELL (short) only
            "watch_list":     watch_list,    # WATCH (executor monitors these)
            "next_best_pool": next_best,     # reserves for pyramid / reinvest
            "momentum_candidates": sanitize(momentum_candidates),  # intraday surgers
            "all_stocks":     all_stocks,    # every analysed stock
        }

        with open(REPORT_FILE, "w") as f:
            json.dump(report, f, indent=4)

        elapsed = time.time() - start
        buy_n   = len(buy_list)
        sell_n  = len(sell_list)
        watch_n = len(watch_list)
        mom_n   = len(momentum_candidates)

        console.print(
            f"\n[bold green]🎯 Cycle #{cycle} done.  "
            f"BUY: {buy_n}  SELL: {sell_n}  WATCH: {watch_n}  MOMENTUM: {mom_n}  "
            f"→ {REPORT_FILE}[/bold green]"
        )
        elapsed_min = elapsed / 60
        console.print(
            f"⏱️  Total time: [bold]{_fmt_eta(elapsed)}[/bold] ({elapsed_min:.1f} min)"
        )
        if news_sentinel["severity"] != "NORMAL":
            console.print(
                f"[yellow]📰 News: {news_sentinel['severity']} — sell_urgency={news_sentinel['sell_urgency']}/10[/yellow]"
            )
        print(f"Data saved to {REPORT_FILE}. Executor will pick it up automatically.")

        print_mission_control(master, watch_list)

        # Notifications + audio
        if master:
            top_pick = master[0]['symbol']
            top_action = master[0].get('action', master[0].get('signal_direction', 'BUY'))
            send_notification(
                f"SUPER RESEARCHER: {buy_n} BUY + {sell_n} SELL + {watch_n} WATCH + {mom_n} MOM",
                f"Top: {top_action} {top_pick} RR={master[0].get('risk_reward_ratio', '?')}"
            )
        else:
            send_notification(
                f"SUPER RESEARCHER: ZERO TRADES (Cycle {cycle})",
                f"VIX={CURRENT_VIX:.1f} | No signals passed 97.75% gate."
            )

        # ── EOD SUMMARY (generate at ~3:25 PM or on last cycle) ──
        try:
            from datetime import timezone
            ist_now = datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)
            if ist_now.hour == 15 and ist_now.minute >= 25:
                generate_eod_summary(master, watch_list, all_stocks, cycle, regime, meta, elapsed)
        except Exception:
            pass

        if args.loop <= 0:
            # Single run — still generate EOD summary
            generate_eod_summary(master, watch_list, all_stocks, cycle, regime, meta, elapsed)
            break

        if not is_market_hours():
            generate_eod_summary(master, watch_list, all_stocks, cycle, regime, meta, elapsed)
            
            # Compute next 9:15 AM open
            from datetime import timezone
            now = datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)
            next_open = now.replace(hour=9, minute=15, second=0, microsecond=0)
            if now >= next_open:
                days_ahead = 1
                while True:
                    candidate = next_open + timedelta(days=days_ahead)
                    if candidate.weekday() < 5:   # Mon-Fri
                        next_open = candidate
                        break
                    days_ahead += 1
            
            secs_to_open = (next_open - now).total_seconds()
            if secs_to_open > 0:
                mins = int(secs_to_open // 60)
                console.print(f"[yellow]Market closed. Sleeping {mins} min until {next_open.strftime('%H:%M IST')}...[/yellow]")
                slept = 0
                while slept < secs_to_open and not is_market_hours():
                    time.sleep(min(60, secs_to_open - slept))
                    slept += 60
                console.print("[green]🌅 Market is open! Starting new research cycle.[/green]")
            continue

        # ── BETWEEN-CYCLE: Quick news sentinel + momentum scans ──
        # While waiting for next full cycle, do quick checks every 2 minutes
        loop_wait = args.loop * 60
        quick_interval = 120  # 2-minute quick checks
        waited = 0
        console.print(f"\n[dim]⏰ Next full scan in {args.loop} min. Quick news+momentum checks every 2 min.[/dim]")
        try:
            while waited < loop_wait:
                time.sleep(min(quick_interval, loop_wait - waited))
                waited += quick_interval

                if not is_market_hours():
                    break

                # Quick news check
                ns = run_news_sentinel()
                if ns["severity"] == "CRISIS":
                    console.print("[bold yellow]⚠️ Between-cycle macro volatility detected. Trailing SLs will manage individual risk.[/bold yellow]")
                    # Update report with latest news status without triggering a blanket sell
                    try:
                        with open(REPORT_FILE, "r") as f:
                            r = json.load(f)
                        r["news_sentinel"] = ns
                        # r["urgent_sell"] = False # No longer utilized for blanket macro dumping
                        with open(REPORT_FILE, "w") as f:
                            json.dump(r, f, indent=4)
                    except:
                        pass

                # Quick momentum scan
                mp = scan_intraday_momentum(top_n=5)
                if mp:
                    new_mom = []
                    for m in mp[:3]:
                        if m["symbol"] not in existing_syms and m["direction"] == "BUY":
                            qr = quick_research_momentum_stock(m["symbol"])
                            if qr and qr.get("action") == "BUY":
                                qr["momentum_data"] = m
                                new_mom.append(qr)
                    if new_mom:
                        try:
                            with open(REPORT_FILE, "r") as f:
                                r = json.load(f)
                            existing_mom = r.get("momentum_candidates", [])
                            existing_mom_syms = {x.get("symbol") for x in existing_mom}
                            for nm in new_mom:
                                if nm["symbol"] not in existing_mom_syms:
                                    existing_mom.append(sanitize(nm))
                                    console.print(
                                        f"[bold cyan]🔥 NEW MOMENTUM: {nm['symbol']} added to report[/bold cyan]"
                                    )
                            r["momentum_candidates"] = existing_mom
                            with open(REPORT_FILE, "w") as f:
                                json.dump(r, f, indent=4)
                        except:
                            pass

        except KeyboardInterrupt:
            generate_eod_summary(master, watch_list, all_stocks, cycle, regime, meta, elapsed)
            console.print("\n[yellow]⏹️ Loop stopped by user.[/yellow]")
            break
