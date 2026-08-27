# ── STATIC IP PROXY — MUST BE FIRST ──────────────────────────────
import os as _os
_http_proxy = _os.getenv("HTTPS_PROXY") or _os.getenv("HTTP_PROXY") or "http://127.0.0.1:8899"
if _http_proxy:
    _os.environ["HTTPS_PROXY"] = _http_proxy
    _os.environ["HTTP_PROXY"] = _http_proxy
    print(f"🔗 STATIC IP: Routing via HTTP proxy {_http_proxy}")
# ─────────────────────────────────────────────────────────────────

import os
import sys
import json
import time
import math
import subprocess
import traceback
import concurrent.futures
import requests
import yfinance as yf
import logging
logging.getLogger("yfinance").setLevel(logging.CRITICAL)
import pandas as pd
import numpy as np
import feedparser
import urllib.parse
import uuid
import argparse
import io

try:
    from statsmodels.tsa.arima.model import ARIMA as _ARIMA
    HAS_STATSMODELS = True
except ImportError:
    HAS_STATSMODELS = False

from datetime import datetime, timedelta, timezone
from functools import partial
from dotenv import load_dotenv
# ── NEXUS ALPHA: OpenAI engine replaces Gemini ────────────────────────────────
import sys as _sys
_sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent.parent))
from research.openai_engine import (
    analyze_with_gemini,   # drop-in — same signature, OpenAI inside
    tier0_skip,
    get_session_cost,
)
# ─────────────────────────────────────────────────────────────────────────────
from research.nexus_sim_engine import run_sim_mode
# ─────────────────────────────────────────────────────────────────────────────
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
    RICH = True
    console = Console(force_terminal=True, color_system="truecolor")
except ImportError:
    RICH = False
    class _C:
        def print(self, *a, **kw):
            import re; print(re.sub(r'\[.*?\]', '', str(a[0]) if a else ""))
        def rule(self, t="", **kw): print(f"\n{'═'*60} {t} {'═'*60}")
    console = _C()

# ═══════════════════════════════════════════════════════════════════════════════
#  CONFIG & AUTH
# ═══════════════════════════════════════════════════════════════════════════════
load_dotenv()
# ── NEXUS ALPHA: OpenAI key (replaces GEMINI_API_KEY) ────────────────────────
OPENAI_API_KEY  = os.getenv("OPENAI_API_KEY", "")
GEMINI_API_KEY  = os.getenv("GEMINI_API_KEY", "")   # kept for backward compat
GEMINI_API_KEY_2 = os.getenv("GEMINI_API_KEY_2", "") # kept for backward compat

if not OPENAI_API_KEY:
    console.print("[bold red]❌ OPENAI_API_KEY not found in .env — add it and restart[/bold red]")
    exit()
else:
    console.print(f"[green]✅ OpenAI API key loaded (GPT-4o-mini → GPT-4o tier system)[/green]")

# Legacy vars — kept so rest of file doesn't break
client = None
current_api_key_idx = 1

# ── NEXUS ALPHA: Shared Config ────────────────────────────────────
try:
    from research.nexus_config import *
    from research.nexus_cost_engine import *
    from research.nexus_trade_journal import *
except ImportError:
    from nexus_config import *
    from nexus_cost_engine import *
    from nexus_trade_journal import *
# ──────────────────────────────────────────────────────────────────
LEARNING_FILE      = "nexus_learning_weights.json"
MYTHOS_MEMORY_FILE = "nexus_mythos_memory.json"

def get_mythos_memory(symbol: str) -> str:
    """Retrieve the last recorded thesis for a stock to maintain narrative arc."""
    try:
        if os.path.exists(MYTHOS_MEMORY_FILE):
            with open(MYTHOS_MEMORY_FILE, "r") as f:
                data = json.load(f)
                return data.get(symbol, {}).get("thesis", "")
    except Exception:
        pass
    return ""

def save_mythos_memory(symbol: str, thesis: str):
    """Save the latest thesis to the Mythos Memory Bank."""
    if not thesis or thesis == "N/A":
        return
    try:
        data = {}
        if os.path.exists(MYTHOS_MEMORY_FILE):
            with open(MYTHOS_MEMORY_FILE, "r") as f:
                data = json.load(f)
        data[symbol] = {
            "thesis": thesis,
            "timestamp": datetime.now().isoformat()
        }
        with open(MYTHOS_MEMORY_FILE, "w") as f:
            json.dump(data, f, indent=4)
    except Exception:
        pass

def _nexus_mythos_init():
    """Boot sequence for the Nexus Mythos consciousness."""
    console.clear()
    console.print(f"\n[bold cyan]{'═' * 80}[/bold cyan]")
    console.print("[bold white]   ⬡  N E XUS  M Y T H O S  v9.4.2 — AUTONOMOUS SENTIENCE INITIALIZED  ⬡[/bold white]")
    console.print(f"[bold cyan]{'═' * 80}[/bold cyan]\n")
    
    with Progress(
        SpinnerColumn(spinner_name="dots12", style="cyan"),
        TextColumn("[bold cyan]{task.description}"),
        BarColumn(bar_width=40, style="dim cyan", complete_style="cyan"),
        console=console
    ) as progress:
        t1 = progress.add_task("Synchronizing Nexus Consciousness...", total=100)
        t2 = progress.add_task("Connecting to Global Narrative Sentinel...", total=100)
        t3 = progress.add_task("Calibrating Probabilistic Convergence Engine...", total=100)
        
        while not progress.finished:
            time.sleep(0.01)
            progress.update(t1, advance=0.9)
            progress.update(t2, advance=0.7)
            progress.update(t3, advance=0.5)

    console.print(f"\n[bold green]   ✅ SENTIENCE ESTABLISHED │ MACRO-REGIME SYNC: {datetime.now().strftime('%H:%M:%S')}[/bold green]")
    console.print(f"[bold cyan]{'═' * 80}[/bold cyan]\n")
    time.sleep(1)


# Global state
NIFTY_HIST  = None
CURRENT_VIX = 15.0
CURRENT_PCR = 1.0

# Fallback Universe (NIFTY 100 for safety, extended dynamically by live fetch)
NIFTY500_UNIVERSE = [
    "ABB.NS", "ACC.NS", "ADANIENSOL.NS", "ADANIENT.NS", "ADANIGREEN.NS", "ADANIPORTS.NS",
    "ADANIPOWER.NS", "AMBUJACEM.NS", "APOLLOHOSP.NS", "ASIANPAINT.NS", "AXISBANK.NS",
    "BAJAJ-AUTO.NS", "BAJAJFINSV.NS", "BAJFINANCE.NS", "BANKBARODA.NS", "BEL.NS",
    "BHARTIARTL.NS", "BHEL.NS", "BPCL.NS", "BRITANNIA.NS", "CANBK.NS", "CHOLAFIN.NS",
    "CIPLA.NS", "COALINDIA.NS", "COLPAL.NS", "DLF.NS", "DRREDDY.NS", "EICHERMOT.NS",
    "GAIL.NS", "GMRINFRA.NS", "GRASIM.NS", "HAL.NS", "HAVELLS.NS", "HCLTECH.NS",
    "HDFCBANK.NS", "HDFCLIFE.NS", "HEROMOTOCO.NS", "HINDALCO.NS", "HINDUNILVR.NS",
    "ICICIBANK.NS", "ICICIGI.NS", "ICICIPRULI.NS", "IDFCFIRSTB.NS", "INDHOTEL.NS",
    "INDUSINDBK.NS", "INFY.NS", "IOC.NS", "IRFC.NS", "ITC.NS", "JINDALSTEL.NS",
    "JSWSTEEL.NS", "KOTAKBANK.NS", "L&TFH.NS", "LT.NS", "LTIM.NS", "M&M.NS",
    "MARICO.NS", "MARUTI.NS", "MAXHEALTH.NS", "NESTLEIND.NS", "NTPC.NS", "ONGC.NS",
    "PAGEIND.NS", "PFC.NS", "PNB.NS", "POWERGRID.NS", "RELIANCE.NS", "SAIL.NS",
    "SBICARD.NS", "SBILIFE.NS", "SBIN.NS", "SHREECEM.NS", "SIEMENS.NS", "SRF.NS",
    "SUNPHARMA.NS", "TATACONSUM.NS", "TATAMOTORS.NS", "TATAPOWER.NS", "TATASTEEL.NS",
    "TCS.NS", "TECHM.NS", "TITAN.NS", "TORNTPHARM.NS", "TRENT.NS", "ULTRACEMCO.NS",
    "UNITDSPR.NS", "VBL.NS", "VEDL.NS", "WIPRO.NS", "YESBANK.NS", "ZOMATO.NS"
]

# ═══════════════════════════════════════════════════════════════════════════════
#  ADAPTIVE CONFIG — weighted scoring dimensions + quality gates
# ═══════════════════════════════════════════════════════════════════════════════
# Config imported above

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
# Brokerage imported from nexus_config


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
                                 capital_per_trade: float = CAPITAL_PER_TRADE) -> dict:
    """Pre-trade viability check: is T1 profit > charges?
    Returns viability dict with net P&L at each target and charge breakdown."""
    # Handle NaN or zero entry_price to prevent crash
    try:
        import math
        if not entry_price or entry_price <= 0 or math.isnan(entry_price):
            return {"t1_viable": True, "net_profit_t1": 0, "charges_at_t1": 0,
                    "net_loss_sl": 0, "charges_at_sl": 0, "min_price_move": 0,
                    "rr_after_charges": 0, "qty": 0}
    except:
        return {"t1_viable": True, "net_profit_t1": 0, "charges_at_t1": 0,
                "net_loss_sl": 0, "charges_at_sl": 0, "min_price_move": 0,
                "rr_after_charges": 0, "qty": 0}

    qty = max(1, int(capital_per_trade / entry_price))
    
    # Detect if this is a short position (target below entry)
    is_short = t1_price < entry_price

    charges_t1 = calculate_round_trip_charges(entry_price, t1_price, qty)
    gross_t1   = (entry_price - t1_price if is_short else t1_price - entry_price) * qty
    net_t1     = gross_t1 - charges_t1["total"]

    charges_sl = calculate_round_trip_charges(entry_price, sl_price, qty)
    gross_sl   = (entry_price - sl_price if is_short else sl_price - entry_price) * qty
    net_sl     = gross_sl - charges_sl["total"]

    min_move   = minimum_price_move(entry_price, qty)

    return {
        "qty":              qty,
        "is_short":         is_short,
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





def _reflect_on_history():
    """
    Agentic self-reflection loop.
    Reviews recent performance and dynamically alters global meta-parameters
    (e.g., minimum composite score, volume surge requirements).
    """
    try:
        if not os.path.exists(TRADE_HISTORY_FILE):
            return
        with open(TRADE_HISTORY_FILE) as f:
            history = json.load(f)
        
        # Analyze last 24 hours of trades
        now = datetime.now()
        recent_trades = []
        for t in history:
            try:
                dt = datetime.fromisoformat(t.get("timestamp", ""))
                if (now - dt).total_seconds() < 86400: # 24 hours
                    recent_trades.append(t)
            except:
                pass
        
        if len(recent_trades) >= 3:
            wins = len([t for t in recent_trades if t.get("outcome") == "WIN"])
            win_rate = wins / len(recent_trades)
            
            # Mythos Adjustment Logic
            if win_rate < 0.40:
                # Losing streak -> Tighten gates
                CONFIG["MIN_COMPOSITE_SCORE"] = min(0.60, CONFIG.get("MIN_COMPOSITE_SCORE", 0.35) + 0.05)
                CONFIG["MIN_VOLUME_SURGE"] = min(2.5, CONFIG.get("MIN_VOLUME_SURGE", 1.3) + 0.2)
                console.print(f"[bold yellow]⚠️ MYTHOS REFLECTION: Recent Win Rate {win_rate*100:.1f}%. Tightening Entry Gates.[/bold yellow]")
            elif win_rate > 0.70:
                # Winning streak -> Expand aggressively
                CONFIG["MIN_COMPOSITE_SCORE"] = max(0.30, CONFIG.get("MIN_COMPOSITE_SCORE", 0.35) - 0.05)
                CONFIG["MIN_VOLUME_SURGE"] = max(1.1, CONFIG.get("MIN_VOLUME_SURGE", 1.3) - 0.2)
                console.print(f"[bold green]🔥 MYTHOS REFLECTION: Recent Win Rate {win_rate*100:.1f}%. Expanding Alpha Net.[/bold green]")
            else:
                console.print(f"[dim cyan]🧠 MYTHOS REFLECTION: Equilibrium state maintained (Win Rate: {win_rate*100:.1f}%).[/dim cyan]")
    except Exception:
        pass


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
      28-35  = SELL_ONLY — no new BUYs
      >= 35  = LOCKED — zero trades
    """
    vix = CURRENT_VIX or 15.0
    if vix >= VIX_LOCKDOWN:
        return "LOCKED"
    elif vix >= VIX_SELL_THRESHOLD:
        return "SELL_ONLY"
    elif vix >= VIX_CAUTIOUS_BUY:
        # BUG FIX: was returning SELL_ONLY for VIX 28-30 AND 25-28
        # VIX 28-30: SELL_ONLY (handled above by VIX_SELL_THRESHOLD=30)
        # VIX 25-28: CAUTIOUS_BUY — relax thresholds slightly vs original
        return "CAUTIOUS_BUY"  # VIX 25-28 → cautious but allows BUY
    elif vix >= VIX_MAX_THRESHOLD:
        return "CAUTIOUS_BUY"  # VIX 25-28 → cautious but allows BUY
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
                prev  = float(hist['Close'].dropna().iloc[-2])
                curr  = float(hist['Close'].dropna().iloc[-1])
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
    """
    Advanced Regime Detection:
    - TRENDING_UP: Strong ADX + Price > SMA20 > SMA50
    - TRENDING_DOWN: Strong ADX + Price < SMA20 < SMA50
    - SIDEWAYS: Weak ADX + Low volatility
    - VOLATILE_EXPANSION: High ATR/VIX or widening BB
    - COMPRESSED_LOW_VOL: Ultra-low BB Width (Breakout imminent)
    - EVENT_DRIVEN: PCR extremes or News intensity (handled by AI override)
    """
    console.print("[bold cyan]📡 Detecting Market Regime (NIFTY 200 Broad Market)...[/bold cyan]")
    try:
        hist = yf.Ticker("^CNX200").history(period="3mo")
        if hist is None or len(hist) < 40:
            hist = yf.Ticker("^NSEI").history(period="3mo")
        if len(hist) < 40:
            return "SIDEWAYS", {}

        close = hist['Close']
        cur   = close.iloc[-1]
        
        # 1. Trend Strength (ADX)
        adx   = _calc_adx(hist, 14)
        
        # 2. Trend Direction (SMA + Slope)
        sma20 = close.rolling(20).mean().iloc[-1]
        sma50 = close.rolling(50).mean().iloc[-1]
        s20   = close.rolling(20).mean().dropna()
        slope = (s20.iloc[-1] - s20.iloc[-10]) / s20.iloc[-10] * 100 if len(s20) >= 10 else 0
        
        # 3. Volatility (ATR & BBW)
        atr_val = _calc_atr_simple(hist)
        atr_norm = (atr_val / cur) * 100
        avg_atr_norm = (close.pct_change().abs().rolling(60).mean().iloc[-1] * 100) or 0.8
        
        bb_mid = close.rolling(20).mean()
        bb_std = close.rolling(20).std()
        bbw = (4 * bb_std / bb_mid).iloc[-1] * 100
        avg_bbw = (4 * bb_std / bb_mid).rolling(60).mean().iloc[-1] * 100
        
        nifty_rsi = calculate_rsi(hist)
        nifty_chg = ((cur - close.iloc[-2]) / close.iloc[-2]) * 100

        # REGIME CLASSIFICATION
        regime = "SIDEWAYS"
        
        # BLEED MARKET DETECTION (Intraday)
        bleed_harvest = False
        try:
            nifty_5m = yf.Ticker("^NSEI").history(period="1d", interval="5m")
            if len(nifty_5m) >= 5:
                recent = nifty_5m.iloc[-4:]
                consecutive_red = all(recent['Close'].iloc[i] < recent['Open'].iloc[i] for i in range(len(recent)))
                lower_highs = all(recent['High'].iloc[i] < recent['High'].iloc[i-1] for i in range(1, len(recent)))
                if consecutive_red and lower_highs and adx < 25:
                    bleed_harvest = True
        except: pass

        if bleed_harvest:
            regime = "BLEED_HARVEST"
        elif adx > 25:
            if cur > sma20 > sma50 and slope > 0.3:
                regime = "TRENDING_UP"
            elif cur < sma20 < sma50 and slope < -0.3:
                regime = "TRENDING_DOWN"
            else:
                regime = "VOLATILE_EXPANSION"
        else:
            if bbw < avg_bbw * 0.75:
                regime = "COMPRESSED_LOW_VOL"
            elif atr_norm > avg_atr_norm * 1.5:
                regime = "VOLATILE_EXPANSION"
            else:
                regime = "SIDEWAYS"

        if bleed_harvest:
            regime = "BLEED_HARVEST"

        # NIFTY % MOVE OVERRIDE (vs prev close — catches gap-ups correctly)
        # NIFTY up >0.5% = TRENDING_UP. Down >0.8% = TRENDING_DOWN.
        # This ensures a 100+ pt NIFTY move is NEVER labelled SIDEWAYS.
        if nifty_chg >= 0.5:
            regime = "TRENDING_UP"
        elif nifty_chg <= -0.8:
            regime = "TRENDING_DOWN"


        # WEIGHT ADJUSTMENTS based on regime
        if regime == "TRENDING_UP":
            CONFIG["W_MOMENTUM"] *= 1.3
            CONFIG["W_TREND"] *= 1.3
        elif regime == "TRENDING_DOWN":
            CONFIG["W_MEAN_REVERSION"] *= 1.4
            CONFIG["W_FUNDAMENTALS"] *= 1.2
        elif regime == "SIDEWAYS":
            CONFIG["W_MEAN_REVERSION"] *= 1.5
            CONFIG["W_STOCHASTIC"] *= 1.3
        elif regime == "VOLATILE_EXPANSION":
            CONFIG["W_VOLUME"] *= 1.4
            CONFIG["W_MONEY_FLOW"] *= 1.3

        # Normalize weights
        wk = [k for k in CONFIG if k.startswith("W_")]
        t  = sum(CONFIG[k] for k in wk)
        if t > 0:
            for k in wk: CONFIG[k] /= t

        meta = {
            "adx": round(adx, 1), "slope": round(slope, 2),
            "bbw": round(bbw, 2), "avg_bbw": round(avg_bbw, 2),
            "atr_norm": round(atr_norm, 2), "avg_atr_norm": round(avg_atr_norm, 2),
            "nifty_rsi": round(nifty_rsi, 1), "nifty_change": round(nifty_chg, 2),
            "nifty": round(cur, 2)
        }

        # 🎯 OUTLIER HUNT MODE: Market bleeding but we find the 1 green stock
        # When NIFTY is down >1%, only buy stocks that are OUTPERFORMING by >2%
        # Worst case = breakeven. Best case = ₹20-50 clean profit.
        outlier_mode = nifty_chg <= -1.0
        if outlier_mode:
            meta["outlier_mode"] = True
            meta["min_relative_strength_override"] = 2.0  # Must be +2% vs NIFTY
            console.print(f"[bold magenta]🎯 OUTLIER HUNT MODE: NIFTY {nifty_chg:.2f}%. Only buying outlier stocks ≥+2% RS.[/bold magenta]")
        else:
            meta["outlier_mode"] = False

        console.print(f"   [bold yellow]REGIME: {regime}[/bold yellow] | ADX: {adx:.1f} | BBW: {bbw:.1f} (Avg: {avg_bbw:.1f})")
        return regime, meta
    except Exception as e:
        console.print(f"   [red]Regime detection failed: {e}[/red]")
        return "SIDEWAYS", {}


def _calc_atr_simple(hist, n=14):
    try:
        high = hist['High']
        low = hist['Low']
        close = hist['Close'].shift(1)
        tr = pd.concat([high-low, (high-close).abs(), (low-close).abs()], axis=1).max(axis=1)
        return tr.rolling(n).mean().iloc[-1]
    except: return 0.0


# ═══════════════════════════════════════════════════════════════════════════════
#  ALGORITHM REGIME SELECTOR — picks active algo profile for current conditions
# ═══════════════════════════════════════════════════════════════════════════════
def get_whitelisted_strategies(regime):
    """
    Mapping of Regimes to Strategy Families:
    - TRENDING_UP: HMA Momentum, SuperTrend, EMA Crossovers, Breakouts
    - TRENDING_DOWN: Mean Reversion, Shorts on Pullbacks, OBV Divergence
    - SIDEWAYS: VWAP Mean Reversion, RSI Extremes, Bollinger Band Mean Reversion
    - VOLATILE_EXPANSION: Keltner Channel, Donchian Breakouts, ATR-based Trailing
    - COMPRESSED_LOW_VOL: Range Breakouts, Bollinger Squeezes
    """
    mapping = {
        "TRENDING_UP": ["HMA_MOMENTUM", "SUPERTREND_TREND", "EMA_CROSS", "BB_BREAKOUT"],
        "TRENDING_DOWN": ["MEAN_REVERSION", "SHORT_PULLBACK", "OBV_DIV"],
        "SIDEWAYS": ["VWAP_REVERSION", "RSI_REVERSION", "BB_REVERSION", "SHORT_PULLBACK",
                    "OBV_DIV", "SUPERTREND_TREND", "MEAN_REVERSION",
                    "BB_BREAKOUT", "HMA_MOMENTUM"],  # Added: gap-up days still need these
        "VOLATILE_EXPANSION": ["KELTNER_MOMENTUM", "DONCHIAN_BREAKOUT", "ATR_TRAIL"],
        "COMPRESSED_LOW_VOL": ["BB_SQUEEZE", "RANGE_BREAKOUT"],
        "EVENT_DRIVEN": ["NEWS_REVERSAL", "SENTIMENT_MOMENTUM"],
        "BLEED_HARVEST": ["SHORT_PULLBACK", "BREAKDOWN", "MOMENTUM_SHORT"]
    }
    return mapping.get(regime, ["BB_BREAKOUT", "SUPERTREND_TREND"])

def select_algorithm_profile(regime, meta):
    """Selects strategy profile and whitelists specific families."""
    vix = meta.get("vix", 15)
    whitelisted = get_whitelisted_strategies(regime)
    
    if regime == "VOLATILE_EXPANSION" or vix > 22:
        profile = "HIGH_VOLATILITY"
        active = ["GARCH", "Keltner", "VROC", "VolSpike", "Velocity", "HeikinAshi"]
        CONFIG["W_VOLUME"] *= 1.3
        CONFIG["W_CONSENSUS"] = 0.08
    elif regime in ("TRENDING_UP", "TRENDING_DOWN"):
        profile = "TREND_FOLLOWING"
        active = ["HMA", "SuperTrend", "ADX", "EMA", "Bayesian", "ARIMA"]
        CONFIG["W_TREND"] *= 1.3
        CONFIG["W_CONSENSUS"] = 0.07
    else:
        profile = "MEAN_REVERSION"
        active = ["VWAP", "RSI", "Bollinger", "Stochastic", "MFI", "Chaikin"]
        CONFIG["W_MEAN_REVERSION"] *= 1.4
        CONFIG["W_CONSENSUS"] = 0.10

    # Renormalise weights to sum to 1.0
    wk = [k for k in CONFIG if k.startswith("W_")]
    t = sum(CONFIG[k] for k in wk)
    if t > 0:
        for k in wk: CONFIG[k] /= t

    console.print(f"   [bold magenta]Algorithm Profile: {profile}[/bold magenta] | Whitelisted: {', '.join(whitelisted)}")
    return {
        "profile": profile,
        "active_indicators": active,
        "whitelisted_strategies": whitelisted
    }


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
    return {"atr": a, "atr_pct": (a / hist['Close'].dropna().iloc[-1]) * 100}


def calc_sr(hist, lb=20):
    h   = hist['High'].iloc[-lb:]
    l   = hist['Low'].iloc[-lb:]
    cur = hist['Close'].dropna().iloc[-1]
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
    cur = hist['Close'].dropna().iloc[-1]
    vv  = vw.iloc[-1]
    return {"vwap": vv, "above": cur > vv, "dist_pct": ((cur - vv) / vv) * 100}


def calc_fibonacci(hist, lb=20):
    high = hist['High'].iloc[-lb:].max()
    low  = hist['Low'].iloc[-lb:].min()
    cur  = hist['Close'].dropna().iloc[-1]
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
    half = int(period / 2)
    sqrt = int(np.sqrt(period))
    w    = np.arange(1, half + 1)
    wma_h = close.rolling(half).apply(lambda x: np.dot(x, w) / w.sum(), raw=True)
    w2    = np.arange(1, period + 1)
    wma_f = close.rolling(period).apply(lambda x: np.dot(x, w2) / w2.sum(), raw=True)
    raw   = (wma_h * 2) - wma_f
    w3    = np.arange(1, sqrt + 1)
    hma   = raw.rolling(sqrt).apply(lambda x: np.dot(x, w3) / w3.sum(), raw=True)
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
        return {"direction": "UP", "flip": False, "value": hist['Close'].dropna().iloc[-1]}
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
        return {"direction": "UP", "flip": False, "value": hist['Close'].dropna().iloc[-1]}


def calc_relative_strength(stock_hist):
    """RS = stock 5-day return minus NIFTY 5-day return."""
    try:
        if NIFTY_HIST is None or len(stock_hist) < 5:
            return 0.0
        s5 = (stock_hist['Close'].dropna().iloc[-1] / stock_hist['Close'].iloc[-5] - 1) * 100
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
#  ALGO 38: ARIMA FORECAST — predicts next-bar price direction
#  Returns: forecast_price, confidence (0-1), signal (BUY/SELL/HOLD)
# ═══════════════════════════════════════════════════════════════════════════════
def calc_arima_forecast(hist, order=(5,1,2), window=60) -> dict:
    """ARIMA price forecast — Algo 38 logic adapted for live NSE data."""
    try:
        if not HAS_STATSMODELS:
            # Fallback: simple EMA crossover forecast if statsmodels missing
            current = float(hist["Close"].dropna().values[-1])
            prev = float(hist["Close"].dropna().values[-2])
            return {"forecast": current, "confidence": 0.5, "signal": "BUY" if current > prev else "SELL"}
        
        import warnings
        warnings.filterwarnings("ignore")
        prices = hist["Close"].dropna().values
        if len(prices) < window:
            return {"forecast": 0.0, "confidence": 0.0, "signal": "HOLD", "error": None}
        series = prices[-window:]
        model = _ARIMA(series, order=order)
        fit = model.fit(method_kwargs={"warn_convergence": False})
        forecast = float(fit.forecast(steps=1)[0])
        current = float(prices[-1])
        # ATR for confidence
        tr = [abs(prices[i] - prices[i-1]) for i in range(1, len(prices))]
        atr = float(sum(tr[-14:]) / 14) if len(tr) >= 14 else 1.0
        err = abs(forecast - current)
        confidence = min(err / max(atr, 0.01), 1.0)
        if forecast > current and confidence >= 0.5:
            signal = "BUY"
        elif forecast < current and confidence >= 0.5:
            signal = "SELL"
        else:
            signal = "HOLD"
        return {
            "forecast":   round(forecast, 2),
            "confidence": round(confidence, 3),
            "signal":     signal,
            "pct_diff":   round((forecast - current) / current * 100, 3),
        }
    except Exception as e:
        return {"forecast": 0.0, "confidence": 0.0, "signal": "HOLD", "error": str(e)}


# ═══════════════════════════════════════════════════════════════════════════════
#  ALGO 47: VPI — Volume Pressure Index (buy vs sell volume estimate)
#  yfinance doesn't give tick buy/sell split, so we estimate:
#    up-bars → buy volume, down-bars → sell volume
# ═══════════════════════════════════════════════════════════════════════════════
def calc_vpi(hist, window=10) -> dict:
    """Volume Pressure Index — Algo 47 logic, estimated from OHLCV."""
    try:
        closes = hist["Close"].values
        volumes = hist["Volume"].values
        if len(closes) < window + 2:
            return {"vpi": 0.0, "state": "BALANCED", "qty_pct": 0.0, "signal": "FLAT"}
        buy_vols, sell_vols = [], []
        for i in range(1, len(closes)):
            if closes[i] >= closes[i-1]:
                buy_vols.append(float(volumes[i]))
                sell_vols.append(0.0)
            else:
                buy_vols.append(0.0)
                sell_vols.append(float(volumes[i]))
        # Rolling window
        rb = sum(buy_vols[-window:])
        rs = sum(sell_vols[-window:])
        total = rb + rs
        vpi = (rb - rs) / total if total > 0 else 0.0
        strength = abs(vpi)
        if strength < 0.20:   state = "BALANCED"
        elif strength < 0.40: state = "WEAK_DOMINANCE"
        elif strength < 0.60: state = "CLEAR_DOMINANCE"
        elif strength < 0.80: state = "STRONG_CONTROL"
        else:                 state = "EXTREME_CONTROL"
        qty_pct = 0 if strength < 0.20 else round(min(strength * 1.25, 1.0), 2)
        signal = "BUY" if vpi > 0.2 else "SELL" if vpi < -0.2 else "FLAT"
        return {
            "vpi":       round(vpi, 4),
            "state":     state,
            "qty_pct":   qty_pct,
            "signal":    signal,
            "buy_vol":   round(rb, 0),
            "sell_vol":  round(rs, 0),
        }
    except:
        return {"vpi": 0.0, "state": "BALANCED", "qty_pct": 0.0, "signal": "FLAT"}


# ═══════════════════════════════════════════════════════════════════════════════
#  ALGO 22/26: NEWS FLOW REACTOR — classifies news into price impact categories
#  Categories: best (+3%) / good (+2%) / neutral (0) / bad (-2%) / worst (-3%)
#  Boosts or reduces AI score based on news sentiment category
# ═══════════════════════════════════════════════════════════════════════════════
_NEWS_BEST_KEYWORDS = [
    "buyback", "record profit", "major acquisition", "breakthrough",
    "strong results", "massive order", "strategic deal", "board recommends dividend",
    "beats estimate", "earnings beat", "upgrades target", "strong guidance",
    "buy rating", "strong buy", "outperform", "block deal buy"
]
_NEWS_GOOD_KEYWORDS = [
    "quarterly beat", "revenue growth", "new partnership", "upgraded guidance",
    "new contract", "expansion", "capacity addition", "order win",
    "accumulate", "buy", "target raised", "overweight"
]
_NEWS_BAD_KEYWORDS = [
    "missed quarterly", "revenue miss", "executive departure", "supply delays",
    "downgrade", "reduce", "underperform", "sell rating", "earnings miss",
    "below estimate", "guidance cut", "profit warning", "cost concerns",
    "fii selling", "promoter pledging"
]
_NEWS_WORST_KEYWORDS = [
    "significant miss", "major legal", "product recall", "fraud", "scam",
    "sebi action", "ban", "default", "npa", "bankruptcy", "insolvency",
    "sharply cut guidance", "material exposure", "regulatory action",
    "stock circuit", "audit concern", "qualified opinion"
]

def classify_news_sentiment(news_text: str, chatter_text: str, broker_text: str) -> dict:
    """
    Algo 22/26: Classify combined news into best/good/neutral/bad/worst.
    Returns category, score_delta (−0.3 to +0.3), and explanation.
    """
    combined = (news_text + " " + chatter_text + " " + broker_text).lower()
    if not combined.strip():
        return {"category": "neutral", "score_delta": 0.0, "reason": "No news"}

    best_hits  = sum(1 for kw in _NEWS_BEST_KEYWORDS  if kw in combined)
    good_hits  = sum(1 for kw in _NEWS_GOOD_KEYWORDS  if kw in combined)
    bad_hits   = sum(1 for kw in _NEWS_BAD_KEYWORDS   if kw in combined)
    worst_hits = sum(1 for kw in _NEWS_WORST_KEYWORDS if kw in combined)

    # Net sentiment score
    net = (best_hits * 3 + good_hits * 1) - (bad_hits * 1 + worst_hits * 3)

    if net >= 4:
        cat, delta = "best",    +0.30
    elif net >= 2:
        cat, delta = "good",    +0.15
    elif net <= -4:
        cat, delta = "worst",   -0.30
    elif net <= -2:
        cat, delta = "bad",     -0.15
    else:
        cat, delta = "neutral",  0.0

    reason = (f"best={best_hits} good={good_hits} bad={bad_hits} worst={worst_hits} "
              f"→ net={net} → {cat}")
    return {"category": cat, "score_delta": delta, "reason": reason}


# ═══════════════════════════════════════════════════════════════════════════════
#  COMPOSITE SCORING — 13 WEIGHTED DIMENSIONS (9 original + 4 algo-derived)
# ═══════════════════════════════════════════════════════════════════════════════
def compute_composite(ind):
    sc = {}
    signal_dir = ind.get("signal_direction", "NONE")

    # Volume — normalise at 2x so a stock with 2x avg vol scores 1.0
    vs = min(ind.get("vol_surge", 1.0) / 2.0, 1.0)
    obv = ind.get("obv", "")
    if obv in ("BULLISH_DIVERGENCE", "BEARISH_DIVERGENCE"):
        vs = min(vs + 0.2, 1.0)
    sc["volume"] = vs

    # Momentum (Signal Intensity)
    rsi = ind.get("rsi", 50)
    # High conviction at extremes: <30 (oversold/bearish momentum) or >70 (overbought/bullish momentum)
    rs = 0.9 if (rsi <= 35 or rsi >= 65) else 0.7 if (rsi <= 40 or rsi >= 60) else 0.4
    
    mh = ind.get("macd_hist", 0)
    mc = ind.get("macd_cross", "NONE")
    # High conviction on fresh crossovers
    ms = 1.0 if mc in ("BULLISH", "BEARISH") else 0.7 if abs(mh) > 0 else 0.5
    
    pc = ind.get("pct_change", 0)
    # High conviction on strong moves (>2% or <-2%)
    ps = 0.9 if abs(pc) >= 2.0 else 0.7 if abs(pc) >= 0.5 else 0.4
    sc["momentum"] = rs * 0.4 + ms * 0.4 + ps * 0.2

    # Trend (Signal Consistency)
    adx = ind.get("adx", 0)
    pdi = ind.get("plus_di", 0)
    mdi = ind.get("minus_di", 0)
    # Strong trend if ADX > 25, regardless of direction
    ts = 0.9 if adx > 25 else 0.6 if adx > 20 else 0.4
    
    if ind.get("bb_squeeze"):
        ts = min(ts + 0.15, 1.0)
    
    # Supertrend alignment
    st_dir = ind.get("supertrend_dir", "NONE")
    if (signal_dir == "BUY" and st_dir == "UP") or (signal_dir == "SELL" and st_dir == "DOWN"):
        ts = min(ts + 0.1, 1.0)
    
    if ind.get("supertrend_flip"):
        ts = min(ts + 0.15, 1.0)
        
    pvsma = ind.get("price_vs_sma20", 0)
    if abs(pvsma) > 0.5:
        ts = min(ts + 0.1, 1.0)
        
    # EMA 9/21 crossover/alignment
    if ind.get("ema_cross") in ("BULLISH", "BEARISH"):
        ts = min(ts + 0.15, 1.0)
    sc["trend"] = ts

    # Mean Reversion
    vd = ind.get("vwap_dist", 0)
    # High conviction if far from VWAP
    sc["mean_reversion"] = 0.9 if abs(vd) >= 3.0 else 0.7 if abs(vd) >= 1.5 else 0.4

    # Fundamentals (Remains slightly bullish biased as long-term health is good for both)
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
            try:
                v = float(v)
                matched = False
                for test, score in tests:
                    if test(v):
                        ft += score
                        matched = True
                        break
                if not matched: ft += 0.2
                fc += 1
            except: pass
    if fc > 0: fs = ft / fc
    sc["fundamentals"] = fs

    sc["news_chatter"] = 0.5

    # Fibonacci
    fp = ind.get("fib_pos", 0.5)
    nk = ind.get("near_key_fib", False)
    sc["fibonacci"] = 0.9 if (nk and (fp < 0.2 or fp > 0.8)) else 0.7 if nk else 0.5

    # Stochastic
    sz  = ind.get("stoch_zone", "NEUTRAL")
    scr = ind.get("stoch_cross", "NONE")
    # High conviction at oversold/overbought with crossover
    sc["stochastic"] = 0.9 if (sz in ("OVERSOLD", "OVERBOUGHT") and scr in ("BULLISH", "BEARISH")) else 0.7 if sz != "NEUTRAL" else 0.5

    # Money Flow
    mz  = ind.get("mfi_zone", "NEUTRAL")
    sc["money_flow"] = 0.9 if mz in ("OVERSOLD", "OVERBOUGHT") else 0.5

    # Consensus — 8-signal voting system
    cs = ind.get("consensus_score", 0)
    sc["consensus"] = 0.9 if abs(cs) >= 4 else 0.8 if abs(cs) >= 3 else 0.7 if abs(cs) >= 2 else 0.5

    # Volume Intelligence
    vroc_val = ind.get("vroc", 0)
    vroc_sc = 0.8 if abs(vroc_val) > 30 else 0.5
    spike_sc = 0.9 if ind.get("vol_spike_flag") else 0.4
    chk_cross = ind.get("chaikin_cross", "NONE")
    chk_sc = 0.9 if chk_cross in ("BULLISH", "BEARISH") else 0.5
    sc["volume_intelligence"] = vroc_sc * 0.35 + spike_sc * 0.35 + chk_sc * 0.30

    # Velocity
    exh = ind.get("exhaustion", "NONE")
    vel = ind.get("velocity", 0)
    acc = ind.get("acceleration", 0)
    if exh in ("SELL_EXHAUSTION", "BUY_EXHAUSTION"):
        sc["velocity"] = 0.9  # high reversal conviction
    elif abs(vel) > 0 and abs(acc) > 0:
        sc["velocity"] = 0.7  # accelerating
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

    # ── Algo 38 ARIMA boost ──
    arima_sig = ind.get("arima_signal", "HOLD")
    arima_conf = float(ind.get("arima_confidence", 0))
    if arima_sig == "BUY" and arima_conf >= 0.5:
        comp = min(comp + 0.08 * arima_conf, 1.0)
    elif arima_sig == "SELL" and arima_conf >= 0.5:
        comp = max(comp - 0.08 * arima_conf, 0.0)

    # ── Algo 47 VPI boost ──
    vpi_sig = ind.get("vpi_signal", "FLAT")
    vpi_qty = float(ind.get("vpi_qty_pct", 0))
    if vpi_sig == "BUY":
        comp = min(comp + 0.06 * vpi_qty, 1.0)
    elif vpi_sig == "SELL":
        comp = max(comp - 0.06 * vpi_qty, 0.0)

    # ── Algo 22/26 News Flow delta ──
    news_delta = float(ind.get("news_flow_delta", 0))
    comp = max(0.0, min(1.0, comp + news_delta * 0.3))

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

    nifty_url = "https://nsearchives.nseindia.com/content/indices/ind_nifty500list.csv"
    nse_url   = "https://www.niftyindices.com/IndexConstituent/ind_nifty500list.csv"
    fallback_url = "https://raw.githubusercontent.com/yash-z/nifty-indices-csv/main/ind_nifty500list.csv"

    # Attempt 1: NSE Archives (Primary)
    for attempt in range(3):
        try:
            session.get("https://www.nseindia.com", timeout=10)
            time.sleep(1)
            response = session.get(nifty_url, timeout=10)

            if response.status_code == 200 and "Company Name" in response.text and "Symbol" in response.text:
                df = pd.read_csv(io.StringIO(response.text))
                tickers = list(set([f"{symbol}.NS" for symbol in df['Symbol']]))
                console.print(f"[green]✅ Universe: {len(tickers)} stocks (NSE Live)[/green]")
                return tickers
        except Exception:
            console.print(f"   [yellow]⚠️ NSE Archives hiccup. Retrying... ({attempt + 1}/3)[/yellow]")
            time.sleep(2)

    console.print("[yellow]❌ NSE Archives blocked. Trying NiftyIndices fallback...[/yellow]")

    # Attempt 2: NiftyIndices (Fallback)
    for attempt in range(3):
        try:
            session.get("https://www.niftyindices.com", timeout=10)
            time.sleep(1)
            response = session.get(nse_url, timeout=10)

            if response.status_code == 200 and "Symbol" in response.text:
                df = pd.read_csv(io.StringIO(response.text))
                tickers = list(set([f"{symbol}.NS" for symbol in df['Symbol']]))
                console.print(f"[green]✅ Universe: {len(tickers)} stocks (NiftyIndices)[/green]")
                return tickers
        except Exception:
            time.sleep(2)

    console.print("[yellow]❌ NSE and NiftyIndices failed. Trying GitHub Mirror fallback...[/yellow]")

    # Attempt 3: GitHub Mirror (Final Fallback)
    try:
        response = session.get(fallback_url, timeout=10)
        if response.status_code == 200 and "Symbol" in response.text:
            df = pd.read_csv(io.StringIO(response.text))
            tickers = list(set([f"{symbol}.NS" for symbol in df['Symbol']]))
            console.print(f"[green]✅ Universe: {len(tickers)} stocks (GitHub Mirror)[/green]")
            return tickers
    except Exception:
        pass

    console.print("[red]❌ All NSE fetch methods failed. Please check your internet connection or NSE site status.[/red]")
    return []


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

        # Skip if price data is NaN
        import math
        _raw_close = hist['Close'].dropna()
        if len(_raw_close) < 10 or math.isnan(float(_raw_close.iloc[-1])):
            return None

        latest_close = float(hist['Close'].dropna().iloc[-1])
        prev_close = float(hist['Close'].dropna().iloc[-2])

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
        arima    = calc_arima_forecast(hist)
        vpi_data = calc_vpi(hist)

        # Liquidity filter
        avg_to = (vol_prev_month * latest_close) / 1e7
        if avg_to < CONFIG["MIN_LIQUIDITY_CR"]:
            return None

        # RS quality gate
        if rs < CONFIG["MIN_RELATIVE_STRENGTH"]:
            return None

        # 🎯 OUTLIER HUNT ENFORCEMENT: On red market days, ONLY allow stocks
        # that are genuinely green vs the falling market (RS >= +2%)
        if meta.get("outlier_mode"):
            min_rs_required = meta.get("min_relative_strength_override", 2.0)
            if rs < min_rs_required or pct_change <= 0:
                return None  # Stock is also red — skip it, not an outlier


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
        if rsi_7 > 60:                bull_score += 1
        elif rsi_7 < 40:              bear_score += 1
        
        # Mean Reversion signals (Extreme oversold/overbought)
        if rsi_14 < 25: bull_score += 3
        if rsi_14 > 75: bear_score += 3
        if vwap["dist_pct"] < -3.5: bull_score += 2
        if vwap["dist_pct"] > 3.5:  bear_score += 2

        if consensus["consensus_score"] >= 2:  bull_score += 2
        elif consensus["consensus_score"] <= -2: bear_score += 2
        if ha["ha_color"] == "GREEN":  bull_score += 1
        elif ha["ha_color"] == "RED":  bear_score += 1
        if pct_change > 0.5:          bull_score += 1
        elif pct_change < -0.5:       bear_score += 1

        # ── BLEED_HARVEST STRATEGIES ──
        is_short_pullback = (st["direction"] == "DOWN" and 
                             abs(latest_close - ema_data["ema9"]) / ema_data["ema9"] < 0.005 and 
                             vol_surge_ratio > 1.5 and rsi_14 < 50)
        
        is_breakdown = (latest_close < sr.get("s1", 0) and 
                        vol_surge_ratio > 2.5 and pct_change < -1.5)
        
        is_momentum_short = (pct_change < -2.0 and vol_surge_ratio > 3.0)

        # Ranking components for priority_key
        s_vol_strength = min(vol_surge_ratio / 5.0, 1.0)
        s_price_velocity = min(abs(velocity.get("velocity", 0)) / 2.0, 1.0)
        s_breakdown_strength = 1.0 if is_breakdown else (0.5 if is_short_pullback else 0.0)
        
        # Determine direction based on score balance
        signal_direction = "NONE"
        passed_strict_gate = False

        # REGIME OVERRIDE: If BLEED_HARVEST, focus heavily on shorts
        current_regime = globals().get("CURRENT_REGIME", "SIDEWAYS")
        
        if current_regime == "BLEED_HARVEST":
            if is_short_pullback or is_breakdown or is_momentum_short or bear_score >= 2:
                signal_direction = "SELL"
                passed_strict_gate = True # In bleed mode, these are all strict enough
        else:
            if bull_score >= bear_score and bull_score >= 3:
                if trading_mode == "FULL":
                    signal_direction = "BUY"
                    if (has_bb_squeeze_breakout and has_macd_bullish_cross) or (rsi_14 < 20):
                        passed_strict_gate = True
                elif trading_mode == "CAUTIOUS_BUY":
                    has_any_strict = has_bb_squeeze_breakout or has_macd_bullish_cross or (rsi_14 < 20)
                    if bull_score >= 4 or has_any_strict:
                        signal_direction = "BUY"
                        if (has_bb_squeeze_breakout and has_macd_bullish_cross) or (rsi_14 < 20):
                            passed_strict_gate = True
                    else:
                        signal_direction = "WATCH"
                elif trading_mode == "SELL_ONLY":
                    signal_direction = "NONE"
            
            if bear_score > bull_score and bear_score >= 3:
                if trading_mode in ("FULL", "SELL_ONLY"):
                    signal_direction = "SELL"
                    if (has_bb_squeeze_breakdown and has_macd_bearish_cross) or (rsi_14 > 80):
                        passed_strict_gate = True

        # If no clear direction but strong volume, let Gemini decide
        if signal_direction == "NONE" and vol_surge_ratio >= 1.5:
            if trading_mode in ("FULL", "CAUTIOUS_BUY"):
                signal_direction = "WATCH"
            elif trading_mode == "SELL_ONLY" and bear_score >= 2:
                signal_direction = "SELL"

        # Minimum volume threshold to even consider the stock
        if vol_surge_ratio < effective_min_vol_surge:
            if signal_direction != "SELL" and not passed_strict_gate and current_regime != "BLEED_HARVEST":
                return None  # Not enough volume interest

        # PCR soft check — warn but don't reject
        pcr_ok = pcr_allows_buy()
        if signal_direction == "BUY" and not pcr_ok:
            signal_direction = "WATCH"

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
            # BLEED_HARVEST specific components
            "s_vol_strength": s_vol_strength,
            "s_price_velocity": s_price_velocity,
            "s_breakdown_strength": s_breakdown_strength,
            "is_short_pullback": is_short_pullback,
            "is_breakdown": is_breakdown,
            "is_momentum_short": is_momentum_short,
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
                progress=False, threads=True, timeout=30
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
        
        # ── BLEED_HARVEST RANKING ──
        if globals().get("CURRENT_REGIME") == "BLEED_HARVEST":
            # score = volume_strength + price_velocity + breakdown_strength - cost_penalty
            # map cost_penalty from brokerage_viability
            cp = 0
            brok = x.get("brokerage_data", {})
            if brok and not brok.get("t1_viable"):
                cp = 0.5 # penalty for low net profit
            
            # Using components calculated in fast_scan
            base = (x.get("s_vol_strength", 0.5) + 
                    x.get("s_price_velocity", 0.5) + 
                    x.get("s_breakdown_strength", 0.0) - cp)
            return base

        # Massive premium for strict gate stocks (BB+MACD = 97.75% for BUY, similarly strong for SELL)
        if x.get('passed_90pct_gate'):
            base *= 1.5
            
        # Add conviction boost from secondary signals
        base += x.get('conviction_boost', 0)
        
        # Direction-neutral boosts
        st_dir = x.get('supertrend_dir', 'NONE')
        sig_dir = x.get('signal_direction', 'NONE')
        
        # Boost if trend aligns with signal
        if (sig_dir == "BUY" and st_dir == "UP") or (sig_dir == "SELL" and st_dir == "DOWN"):
            base *= 1.15
        
        if x.get('supertrend_flip'):
            base *= 1.20 # fresh trend change is high priority
            
        # Relative Strength (RS) — positive RS is good for BUY, negative RS is good for SELL
        rs = x.get('relative_strength', 0)
        if (sig_dir == "BUY" and rs > 1.5) or (sig_dir == "SELL" and rs < -1.5):
            base *= 1.10
            
        # [R2] Hot-sector premium: apply if sector momentum aligns with trade
        sec_mom = x.get('sector_momentum_score', 0.5)
        if sig_dir == "BUY":
            if sec_mom >= 0.70: base *= 1.12
            elif sec_mom <= 0.30: base *= 0.90
        elif sig_dir == "SELL":
            if sec_mom <= 0.30: base *= 1.12
            elif sec_mom >= 0.70: base *= 0.90
            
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
        
        # AGENTIC FALLBACK: YFinance Native News Pipeline
        yf_n = []
        try:
            for item in yf.Ticker(f"{sym}.NS").news[:3]:
                yf_title = item.get("title", "")
                if yf_title: yf_n.append(yf_title)
        except Exception:
            pass
            
        combined = et + mc + toi + other + yf_n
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

        if len(crisis_hits) >= 3:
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
                                   group_by="ticker", progress=False, threads=True)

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

        # Robust extraction for potential MultiIndex DataFrames
        if 'Close' in hist.columns:
            close = hist['Close']
            if isinstance(close, pd.DataFrame):
                # Flatten if it's a MultiIndex or DataFrame with ticker columns
                close = close.iloc[:, 0]
        else:
            # Fallback for older yfinance versions or different structures
            close = hist.iloc[:, 0]
            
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
def compute_ai_score(s: dict, a: dict) -> float:
    """
    Weighted composite 0–10:
      Signals    30 pts  (aligned/8 × 30)
      Confidence 25 pts  (Gemini confidence × 25)
      R:R        20 pts  (capped at R:R=4 → full marks)
      Volume     15 pts  (surge capped at 3× → full marks)
      Momentum   10 pts  (SuperTrend UP +4, flip +2, RS>0 +2, weekly bullish +2)
    """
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
    
    # ── NEXUS ALPHA: MARKET REGIME BOOST ─────────────────────────────
    # If Nifty is up significantly, everything gets a boost. 
    # If Nifty is up 0.8% (approx 175 pts), we add 1.5 pts to all scores.
    nifty_chg = float(s.get("nifty_pct_change", 0))
    if nifty_chg > 0.3:
        boost = min(nifty_chg * 2.0, 2.0) # Cap boost at +2.0
        raw += boost * 10 # Scale boost to pts
        
    # ── NEXUS ALPHA: BROKERAGE AWARENESS ─────────────────────────────
    # If round-trip charges (₹40+) eat > 30% of T1 profit, penalize score.
    try:
        from nexus_alpha.research.nexus_cost_engine import estimate_total_costs
        price = float(s.get("price", 0))
        t1 = float(a.get("targets", {}).get("t1", price * 1.01))
        # Estimate for 10k capital allocation (~₹2500 per trade)
        qty = max(1, int(2500 / price))
        costs = estimate_total_costs(price, t1, qty)
        profit = abs(t1 - price) * qty
        if profit > 0:
            cost_ratio = costs['total'] / profit
            if cost_ratio > 0.4: # Cost is 40% of profit
                raw -= 20 # -2.0 pt penalty
                console.print(f"  [dim]⚠️ {s['symbol']} AI penalized: High brokerage ratio ({cost_ratio:.1%})[/dim]")
            elif cost_ratio > 0.2: # Cost is 20% of profit
                raw -= 10 # -1.0 pt penalty
    except: pass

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
    """Phase B — printed after Gemini returns. Enhanced with Mythos Aesthetic."""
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
    ai_col = "green" if ai >= 7.5 else "cyan" if ai >= 6.5 else "yellow" if ai >= 5 else "red"
    sent_icon = {"BULLISH": "🟢", "BEARISH": "🔴", "NEUTRAL": "🟡"}.get(sentiment, "⚪")

    # Volume health indicator
    vh = s.get('vol_health', 'N/A')
    vh_col = "green" if vh == "HEALTHY" else "yellow" if vh == "CAUTION" else "red"
    
    # Header Info
    header_text = (
        f"[bold white]{s.get('symbol')} │ {s.get('name', '')}[/bold white]\n"
        f"[dim]Price: ₹{price:.2f} ({s.get('pct_change', 0):+.2f}%) │ Sector: {s.get('sector', 'N/A')}[/dim]"
    )
    
    # Stats Grid
    stats_text = (
        f"Sentiment: {sent_icon} [bold]{sentiment}[/bold] │ Momentum: [italic]{momentum}[/italic] │ Sigs: [bold]{sigs}/8[/bold]\n"
        f"AI Score: [bold {ai_col}]{ai:.1f}/10[/bold {ai_col}] [{ai_col}]{bar}[/{ai_col}] │ Conf: [bold]{conf * 100:.0f}%[/bold] │ R:R: [bold]{rr:.1f}[/bold]\n"
        f"Vol Health: [{vh_col}]{vh}[/{vh_col}] │ Vol Surge: [cyan]{float(s.get('vol_surge', s.get('vol_surge_ratio', 1))):.2f}x[/cyan] │ OBV: {s.get('vol_obv_trend', '?')}"
    )

    # Entry/Exit Panel
    if action in ("BUY", "SELL"):
        action_col = "green" if action == "BUY" else "red"
        action_icon = "🔥" if action == "BUY" else "🩸"
        entry_text = (
            f"{'Entry' if action == 'BUY' else 'Short'}: [cyan]₹{e_price:.2f}[/cyan] ({e_timing}) │ "
            f"SL: [red]₹{sl:.2f}[/red]\n"
            f"T1: [green]₹{t1:.2f}[/green] │ T2: [green]₹{t2:.2f}[/green] │ T3: [bold green]₹{t3:.2f}[/bold green]"
        )
        # Brokerage viability
        brok = a.get('brokerage_data', {})
        if brok:
            entry_text += (
                f"\n[dim]Charges: ₹{brok.get('charges_at_t1', 0):.0f} │ Net@T1: [/dim][bold green]₹{brok.get('net_profit_t1', 0):.0f}[/bold green] │ "
                f"[dim]Min Move: ₹{brok.get('min_price_move', 0):.2f}[/dim]"
            )
    elif action == "WATCH":
        action_col = "yellow"
        action_icon = "👁"
        cond = watch_c or (cats[0] if cats else thesis[:90] if thesis else "Wait for structure.")
        entry_text = f"Condition: [bold yellow]{cond}[/bold yellow]"
    else:
        action_col = "dim white"
        action_icon = "🧊"
        entry_text = f"Reason: [dim]{thesis[:100]}[/dim]"

    # Main Analysis Content
    content_text = f"{stats_text}\n\n{entry_text}"
    if thesis:
        content_text += f"\n\n[bold white]NEXUS THESIS:[/bold white]\n[italic dim]{thesis}[/italic dim]"
    
    if cats:
        content_text += f"\n\n[bold cyan]CATALYSTS:[/bold cyan] [dim]{', '.join(cats[:3])}[/dim]"
    
    if risks:
        content_text += f"\n[bold red]RISKS:[/bold red] [dim]{', '.join(risks[:2])}[/dim]"

    # Multi-Agent Council Debate
    council = a.get("council_debate")
    if council:
        content_text += f"\n\n[bold cyan]🏛 MULTI-AGENT COUNCIL DEBATE:[/bold cyan]"
        content_text += f"\n[dim][bold]THE QUANT:[/bold] {council.get('quant', 'N/A')}[/dim]"
        content_text += f"\n[dim][bold]RISK MGR:[/bold] {council.get('risk_manager', 'N/A')}[/dim]"
        content_text += f"\n[dim][bold]CONTRARIAN:[/bold] {council.get('contrarian', 'N/A')}[/dim]"

    # Draw the Panel
    panel = Panel(
        content_text,
        title=header_text,
        subtitle=f"[{action_col}]{action_icon}  {action} {action_icon}[/{action_col}]",
        subtitle_align="center",
        border_style="cyan" if action in ("BUY", "SELL") else "dim",
        box=box.DOUBLE_EDGE if action in ("BUY", "SELL") else box.ROUNDED,
        padding=(1, 2)
    )
    
    console.print("\n")
    console.print(panel)

def _display_nexus_thinking(symbol: str):
    """Futuristic thinking animation."""
    with Progress(
        SpinnerColumn(spinner_name="earth", style="cyan"),
        TextColumn(f"[bold dim cyan]Mythos is synthesizing narrative arc for {symbol}...[/bold dim cyan]"),
        console=console,
        transient=True
    ) as progress:
        progress.add_task("", total=None)
        time.sleep(1.2)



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
                title=f"⚔️  {buy_n} SIGNALS — MISSION CONTROL",
                box=box.SIMPLE_HEAD, title_style="bold cyan", show_lines=False
            )
            t.add_column("#",       width=3,  style="bold", justify="right")
            t.add_column("Type",    width=6,  style="bold")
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
                act  = it.get("action", "BUY")
                
                ai_col = "green" if ai >= 7 else "yellow" if ai >= 5 else "red"
                rs_col = "green" if rs > 0 else "red"
                rr_col = "green" if rr >= 2.5 else "yellow" if rr >= 2 else "red"
                act_col = "green" if act == "BUY" else "red"
                
                t.add_row(
                    str(i + 1),
                    f"[{act_col}]{act}[/{act_col}]",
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
#  NEXUS v12 — QUANTUM ARCHITECTURE ENGINE
#  4 Real Edges: ORB | VWAP Reversion | RS Outlier | Quantum HMA
#  Institutional footprints, Adaptive Volatility, Multi-dimensional Resonance.
# ═══════════════════════════════════════════════════════════════════════════════

def _calc_quantum_hma(closes, period=9):
    if len(closes) < period + 3:
        return 0.0, 0.0, 0.0
    s = pd.Series(closes)
    w4 = np.arange(1, 5)
    w9 = np.arange(1, 10)
    w3 = np.arange(1, 4)
    wma4 = s.rolling(4).apply(lambda x: np.dot(x, w4)/w4.sum(), raw=True)
    wma9 = s.rolling(9).apply(lambda x: np.dot(x, w9)/w9.sum(), raw=True)
    raw = (2 * wma4) - wma9
    hma = raw.rolling(3).apply(lambda x: np.dot(x, w3)/w3.sum(), raw=True)
    if pd.isna(hma.iloc[-1]): return 0.0, 0.0, 0.0
    h0 = hma.iloc[-1]
    h1 = hma.iloc[-2]
    h2 = hma.iloc[-3]
    v0 = h0 - h1
    v1 = h1 - h2
    accel = v0 - v1
    return float(h0), float(v0), float(accel)

def _calc_5m_atr(highs, lows, closes, period=14):
    if len(closes) < period + 1: return 0.0
    tr1 = highs[1:] - lows[1:]
    tr2 = np.abs(highs[1:] - closes[:-1])
    tr3 = np.abs(lows[1:] - closes[:-1])
    tr = np.maximum(tr1, np.maximum(tr2, tr3))
    return float(np.mean(tr[-period:]))

def _calc_5m_adx(highs, lows, closes, period=14):
    if len(closes) < period + 1: return 0.0
    up = highs[1:] - highs[:-1]
    dn = lows[:-1] - lows[1:]
    pdm = np.where((up > dn) & (up > 0), up, 0)
    ndm = np.where((dn > up) & (dn > 0), dn, 0)
    atr = _calc_5m_atr(highs, lows, closes, period)
    if atr == 0: return 0.0
    pdi = 100 * np.mean(pdm[-period:]) / atr
    mdi = 100 * np.mean(ndm[-period:]) / atr
    if (pdi + mdi) == 0: return 0.0
    return float(100 * np.abs(pdi - mdi) / (pdi + mdi))

def run_orb_vwap_scan(symbols: list, meta: dict) -> list:
    """
    v11 PRIMARY SCANNER: ORB + VWAP Reversion on Phase 1 survivors.
    Returns list of high-conviction candidates with strategy tag.
    
    ORB: Stock breaks 9:15-9:30 range → pulled back to breakout level → enter on bounce
    VWAP: Stock below VWAP, RSI oversold, last candle green → reversion entry
    """
    results = []
    nifty_chg = meta.get("nifty_pct_change", 0.0)

    # Limit to top 30 to avoid rate limits
    scan_syms = symbols[:30]

    try:
        # Batch download intraday 5m data for all symbols
        tickers_str = " ".join([f"{s}.NS" for s in scan_syms])
        intraday = yf.download(
            tickers_str, period="1d", interval="5m",
            group_by="ticker", progress=False, threads=True
        )
    except Exception as e:
        console.print(f"[dim]ORB/VWAP scan download failed: {e}[/dim]")
        return []

    for sym in scan_syms:
        try:
            # Extract this stock's intraday data
            try:
                if len(scan_syms) == 1:
                    df = intraday.copy()
                else:
                    df = intraday[f"{sym}.NS"].copy()
            except (KeyError, TypeError):
                continue

            if df is None or len(df) < 4:
                continue

            df = df.dropna(subset=["Close"])
            closes = df["Close"].values.astype(float)
            highs  = df["High"].values.astype(float)
            lows   = df["Low"].values.astype(float)
            vols   = df["Volume"].values.astype(float)

            ltp = float(closes[-1])
            if ltp <= 0:
                continue

            # ── VWAP CALCULATION (from today's open) ──────────────────────
            typical_price = (highs + lows + closes) / 3
            cum_vol = vols.cumsum()
            vwap = float((typical_price * vols).cumsum()[-1] / max(cum_vol[-1], 1))

            # ── AVG VOLUME (for surge detection) ──────────────────────────
            avg_vol = float(vols[:-1].mean()) if len(vols) > 1 else float(vols[-1])
            vol_surge = float(vols[-1]) / max(avg_vol, 1)

            # ── RSI FAST (7-period) ────────────────────────────────────────
            if len(closes) >= 8:
                deltas = [closes[i] - closes[i-1] for i in range(1, len(closes))]
                gains  = [max(d, 0) for d in deltas[-7:]]
                losses = [max(-d, 0) for d in deltas[-7:]]
                avg_g  = sum(gains) / 7
                avg_l  = sum(losses) / 7
                rsi = 100 - (100 / (1 + avg_g / max(avg_l, 0.001)))
            else:
                rsi = 50.0

            # ── QUANTUM HMA & VOLATILITY (v12) ──────────────────────────
            atr_5m = _calc_5m_atr(highs, lows, closes, 14)
            adx_5m = _calc_5m_adx(highs, lows, closes, 14)
            atr_pct = (atr_5m / ltp) * 100 if ltp > 0 else 0
            
            q_hma, q_vel, q_accel = _calc_quantum_hma(closes, 9)
            
            # Volume Profiling (Institutional Footprint)
            first_30m_vol_avg = float(vols[:6].mean()) if len(vols) >= 6 else 1.0
            is_inst_vol = vols[-1] > first_30m_vol_avg * 1.5

            # ─────────────────────────────────────────────────────────────
            # STRATEGY 1: ORB (Opening Range Breakout with pullback entry)
            # ─────────────────────────────────────────────────────────────
            if len(df) >= 4:  # need at least 4 bars (9:15, 9:20, 9:25, 9:30)
                or_high = float(highs[:3].max())  # 9:15-9:30 range high
                or_low  = float(lows[:3].min())   # 9:15-9:30 range low
                or_range = or_high - or_low

                # Broke out above OR high + now pulling back to OR high (support retest)
                max_price_today = float(highs.max())
                broke_out_above = max_price_today > or_high * 1.002  # confirmed breakout
                pullback_to_support = ltp <= or_high * 1.005  # pulled back near OR high
                price_above_or = ltp > or_high  # still above (not broken back)

                if (broke_out_above and pullback_to_support and price_above_or
                        and vol_surge >= 1.5 and or_range > 0):
                    sl_price   = round(or_high * 0.997, 2)  # SL just below OR high
                    t1_price   = round(ltp + or_range * 1.5, 2)  # T1 = 1.5x OR range
                    rr = (t1_price - ltp) / max(ltp - sl_price, 0.01)

                    if rr >= 1.5 and t1_price > ltp > sl_price:
                        results.append({
                            "symbol": sym, "action": "BUY",
                            "strategy_v11": "ORB_PULLBACK",
                            "entry": {"ideal_entry": ltp},
                            "stop_loss_price": sl_price,
                            "targets": {"t1": t1_price, "t2": round(ltp + or_range * 2.5, 2),
                                        "t3": round(ltp + or_range * 4.0, 2)},
                            "risk_reward_ratio": round(rr, 2),
                            "ai_score": 8.0,  # ORB pullback = structural edge
                            "confidence": 80,
                            "vol_surge": round(vol_surge, 2),
                            "vwap": round(vwap, 2),
                            "rsi": round(rsi, 1),
                            "atr": round(or_range * 0.5, 2),
                            "regime_tag": meta.get("regime", "TRENDING_UP"),
                            "strategy_family": "ORB_PULLBACK",
                            "analysis": f"ORB breakout above ₹{or_high:.2f}, pullback entry at ₹{ltp:.2f}. Vol {vol_surge:.1f}x.",
                            "v11": True
                        })
                        continue  # Don't double-count as VWAP too

            # ─────────────────────────────────────────────────────────────
            # STRATEGY 2: VWAP MEAN REVERSION
            # ─────────────────────────────────────────────────────────────
            vwap_gap_pct = (ltp - vwap) / vwap * 100  # negative = below VWAP

            # Below VWAP by 0.3-2%, RSI oversold (<45), last candle green, vol surge
            last_candle_green = len(closes) >= 2 and closes[-1] > closes[-2]
            below_vwap        = -2.0 <= vwap_gap_pct <= -0.3
            rsi_oversold      = rsi < 48
            good_volume       = vol_surge >= 1.3

            if below_vwap and rsi_oversold and last_candle_green and good_volume:
                sl_price = round(ltp * 0.997, 2)  # 0.3% SL — tight
                t1_price = round(vwap, 2)          # T1 = VWAP itself
                t2_price = round(vwap * 1.003, 2)  # T2 = slightly above VWAP
                rr = (t1_price - ltp) / max(ltp - sl_price, 0.01)

                if rr >= 1.5 and t1_price > ltp > sl_price:
                    results.append({
                        "symbol": sym, "action": "BUY",
                        "strategy_v11": "VWAP_REVERSION",
                        "entry": {"ideal_entry": ltp},
                        "stop_loss_price": sl_price,
                        "targets": {"t1": t1_price, "t2": t2_price,
                                    "t3": round(vwap * 1.008, 2)},
                        "risk_reward_ratio": round(rr, 2),
                        "ai_score": 7.8,
                        "confidence": 75,
                        "vol_surge": round(vol_surge, 2),
                        "vwap": round(vwap, 2),
                        "rsi": round(rsi, 1),
                        "atr": round(ltp * 0.005, 2),
                        "regime_tag": meta.get("regime", "SIDEWAYS"),
                        "strategy_family": "VWAP_REVERSION",
                        "analysis": f"VWAP reversion: ₹{ltp:.2f} is {abs(vwap_gap_pct):.2f}% below VWAP ₹{vwap:.2f}. RSI={rsi:.0f}. Bouncing.",
                        "v11": True
                    })

            # ─────────────────────────────────────────────────────────────
            # STRATEGY 3: RS-FORCE (Relative Strength Outlier)
            # ─────────────────────────────────────────────────────────────
            # Compares stock performance vs Nifty since market open
            if nifty_chg != 0:
                stock_chg = (ltp - float(df["Open"].iloc[0])) / float(df["Open"].iloc[0]) * 100
                rs_factor = stock_chg - nifty_chg
                
                # If stock is UP while Nifty is DOWN, or stock is UP 2x more than Nifty
                is_rs_outlier = (stock_chg > 0.5 and rs_factor > 1.5) or (nifty_chg < -0.5 and stock_chg > 0)
                
                if is_rs_outlier and vol_surge >= 2.0:
                    results.append({
                        "symbol": sym, "action": "BUY",
                        "strategy_v11": "RS_FORCE_OUTLIER",
                        "entry": {"ideal_entry": ltp},
                        "stop_loss_price": round(ltp * 0.994, 2), # 0.6% SL
                        "targets": {"t1": round(ltp * 1.015, 2), "t2": round(ltp * 1.03, 2),
                                    "t3": round(ltp * 1.05, 2)},
                        "risk_reward_ratio": 2.5,
                        "ai_score": 8.5, # Highest conviction: fighting market gravity
                        "confidence": 90,
                        "vol_surge": round(vol_surge, 2),
                        "vwap": round(vwap, 2),
                        "rs_factor": round(rs_factor, 2),
                        "regime_tag": meta.get("regime", "TRENDING"),
                        "strategy_family": "RS_OUTLIER",
                        "analysis": f"RS-FORCE: Stock up {stock_chg:.2f}% vs Nifty {nifty_chg:.2f}%. RS Factor: {rs_factor:.1f}. Moving against gravity.",
                        "v11": True
                    })
                    
            # ─────────────────────────────────────────────────────────────
            # STRATEGY 4: QUANTUM HMA ENGINE
            # ─────────────────────────────────────────────────────────────
            if q_hma > 0 and adx_5m > 25 and atr_pct > 0.15:
                # Upward trend accelerating with Institutional Vol
                if ltp > q_hma and q_vel > 0 and q_accel > 0 and is_inst_vol:
                    sl_price = round(ltp - (1.5 * atr_5m), 2)
                    t1_price = round(ltp + (2.0 * atr_5m), 2)
                    t2_price = round(ltp + (3.5 * atr_5m), 2)
                    rr = (t1_price - ltp) / max(ltp - sl_price, 0.01)
                    
                    if rr >= 1.5 and t1_price > ltp > sl_price:
                        results.append({
                            "symbol": sym, "action": "BUY",
                            "strategy_v11": "QUANTUM_HMA",
                            "entry": {"ideal_entry": ltp},
                            "stop_loss_price": sl_price,
                            "targets": {"t1": t1_price, "t2": t2_price, "t3": round(ltp + (5.0*atr_5m), 2)},
                            "risk_reward_ratio": round(rr, 2),
                            "ai_score": 9.0, # Quantum edge
                            "confidence": 95,
                            "vol_surge": round(vol_surge, 2),
                            "vwap": round(vwap, 2),
                            "atr_pct": round(atr_pct, 2),
                            "adx": round(adx_5m, 1),
                            "q_vel": round(q_vel, 3),
                            "regime_tag": meta.get("regime", "TRENDING"),
                            "strategy_family": "QUANTUM_HMA",
                            "analysis": f"QUANTUM HMA: Vel {q_vel:.2f}, Accel {q_accel:.2f}. ADX {adx_5m:.1f}. Inst Volume confirmed.",
                            "v11": True
                        })

        except Exception as e:
            continue  # Skip failed stocks silently

    if results:
        orb_c  = sum(1 for r in results if r['strategy_v11']=='ORB_PULLBACK')
        vwap_c = sum(1 for r in results if r['strategy_v11']=='VWAP_REVERSION')
        rs_c   = sum(1 for r in results if r['strategy_v11']=='RS_FORCE_OUTLIER')
        q_c    = sum(1 for r in results if r['strategy_v11']=='QUANTUM_HMA')
        console.print(f"[bold cyan]  🌌 v12 Quantum Scanner: {len(results)} signals "
                      f"({orb_c} ORB, {vwap_c} VWAP, {rs_c} RS-FORCE, {q_c} QUANTUM)[/bold cyan]")
    else:
        console.print("[dim]  v12 Quantum Scanner: No edge setups this cycle.[/dim]")

    return results


# ═══════════════════════════════════════════════════════════════════════════════
#  SINGLE RESEARCH CYCLE
# ═══════════════════════════════════════════════════════════════════════════════
def run_research_cycle(regime, meta):
    """One full research pass. Returns (buy_list, watch_list, next_best_pool, all_stocks)."""

    cycle_start = time.time()
    cycle_id = f"CYC-{int(time.time())}"
    console.print(f"[dim]⏱ Cycle ID: {cycle_id} | Regime: {regime}[/dim]")

    # ── DAILY SELF-OPTIMIZATION — Market Aware Tuning ─────────────────
    # Fetch Nifty/Sensex for dynamic regime adjustment
    try:
        # Use 2d data to get yesterday's close — correctly detects gap-up days

        nifty_data = yf.download("^NSEI", period="2d", interval="5m", progress=False)
        if not nifty_data.empty:
            close_col = nifty_data['Close'] if 'Close' in nifty_data else nifty_data.iloc[:, 1]
            # Yesterday's last close = reference point
            today_date = close_col.index[-1].date()
            prev_closes = close_col[close_col.index.date < today_date].dropna()
            today_closes = close_col[close_col.index.date == today_date].dropna()

            if len(prev_closes) > 0 and len(today_closes) > 0:
                n_prev_close = float(prev_closes.iloc[-1].item() if hasattr(prev_closes.iloc[-1], 'item') else prev_closes.iloc[-1])
                n_cur        = float(today_closes.iloc[-1].item() if hasattr(today_closes.iloc[-1], 'item') else today_closes.iloc[-1])
                nifty_chg    = ((n_cur - n_prev_close) / n_prev_close) * 100
            else:
                # Fallback: intraday open vs now
                open_col = nifty_data['Open'] if 'Open' in nifty_data else nifty_data.iloc[:, 0]
                n_open   = float(open_col.iloc[0].item() if hasattr(open_col.iloc[0], 'item') else open_col.iloc[0])
                n_cur    = float(close_col.iloc[-1].item() if hasattr(close_col.iloc[-1], 'item') else close_col.iloc[-1])
                nifty_chg = ((n_cur - n_open) / n_open) * 100

            meta["nifty_pct_change"] = float(nifty_chg)

            # ⚙️ ADAPTIVE GEARBOX: Jack of All Trades (vs prev close)
            if nifty_chg > 0.3:
                meta["dynamic_min_ai"] = 6.5
                meta["dynamic_min_vol"] = 1.2
                console.print(f"[bold green]🚀 GEAR 3 (Aggressive): NIFTY {nifty_chg:+.2f}% vs yesterday. Gates lowered.[/bold green]")
            elif nifty_chg < -0.5:
                meta["dynamic_min_ai"] = 8.5
                meta["dynamic_min_vol"] = 2.2
                console.print(f"[bold red]🛡️ GEAR 1 (Defensive): NIFTY {nifty_chg:+.2f}% vs yesterday. Gates tightened.[/bold red]")
            else:
                meta["dynamic_min_ai"] = 7.0
                meta["dynamic_min_vol"] = 1.6
                console.print(f"[bold blue]⚖️ GEAR 2 (Balanced): NIFTY {nifty_chg:+.2f}% vs yesterday.[/bold blue]")

    except Exception as e:
        meta["nifty_pct_change"] = 0.0
        meta["dynamic_min_ai"]  = MIN_AI_SCORE
        meta["dynamic_min_vol"] = MIN_VOLUME_SURGE


    tickers = fetch_live_nifty_500()
    if not tickers:
        return [], [], [], []

    top, next_best = build_market_matrix(tickers)
    if not top:
        return [], [], [], []

    # ── v11 EDGE-FIRST SCANNER (runs before slow AI pipeline) ────────────
    # ORB + VWAP signals on Phase 1 survivors — no lagging confirmations
    top_syms = [c['symbol'] for c in top]
    v11_signals = run_orb_vwap_scan(top_syms, meta)

    # Strategy Router: Get whitelisted families for the current regime
    algo_profile = select_algorithm_profile(regime, meta)
    whitelisted_families = algo_profile["whitelisted_strategies"]

    corr_warnings = check_correlations([c['symbol'] for c in top])
    for s1_sym, s2_sym, cv in corr_warnings:
        console.print(f"[yellow]⚠️ Corr: {s1_sym}↔{s2_sym} (r={cv:.2f})[/yellow]")


    # ── CAVEMAN MODE: COST REDUCTION ──────────────────────────────
    # 1. v11 signals (ORB/VWAP/RS) already have edge — bypass AI loop
    # 2. Limit deep AI analysis to Top 5 non-v11 stocks only
    DEEP_ANALYSE_LIMIT = 5 
    
    v11_syms = {sig['symbol'] for sig in v11_signals}
    ai_candidates = [c for c in top if c['symbol'] not in v11_syms]
    
    TOTAL      = len(ai_candidates)
    master     = []    # BUY
    watch_list = []    # WATCH
    all_stocks = []    # ALL analysed

    est_phase3_per_stock = 12
    est_phase3 = min(TOTAL, DEEP_ANALYSE_LIMIT) * est_phase3_per_stock
    phase3_start = time.time()

    console.print(f"\n[bold cyan]{'═' * 70}[/bold cyan]")
    console.print(
        f"[bold cyan]  🔬 TIERED ANALYSIS — {TOTAL} STOCKS  │  DEEP AI: TOP {DEEP_ANALYSE_LIMIT}[/bold cyan]"
    )
    console.print(
        f"[bold cyan]  ⏱  Estimated AI time: ~{_fmt_eta(est_phase3)}[/bold cyan]"
    )
    console.print(f"[bold cyan]{'═' * 70}[/bold cyan]")

    for i, s in enumerate(ai_candidates):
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

        a = None
        # ── TIERED AI GATE ───────────────────────────────────────────
        # FORCED: Analyze all 21 stocks to ensure no surging movers are missed
        if i < 21:
            # Phase A: fetch news/chatter/broker
            news, chatter, broker = fetch_all_intel(s)
            has_news = bool(news or chatter or broker)
            news_flow = classify_news_sentiment(news, chatter, broker)
            s["news_flow_category"] = news_flow["category"]
            _print_scan_header(s, i, TOTAL, has_news)
            
            # Phase B: call AI (NEXUS ALPHA)
            _display_nexus_thinking(s['symbol'])
            past_thesis = get_mythos_memory(s['symbol'])
            a = analyze_with_gemini(s, news, chatter, broker, regime,
                                    current_vix=CURRENT_VIX or 15.0,
                                    current_pcr=CURRENT_PCR or 1.0,
                                    trading_mode=trading_mode,
                                    news_sentinel=news_sentinel,
                                    past_thesis=past_thesis)
            
            if a and a.get("indicator_confluence"):
                save_mythos_memory(s['symbol'], a.get("indicator_confluence"))
            # FORCE DISPLAY AI Analysis (bringing back the "old" feature user missed)
            # [R6] COUNCIL CONSENSUS GATE (only fires if Tier 2 council ran)
            if a and a.get("action") == "BUY" and a.get("council_debate"):

                council = a.get("council_debate", {})
                q_txt = council.get("quant", "").lower()
                r_txt = council.get("risk_manager", "").lower()
                c_txt = council.get("contrarian", "").lower()
                
                # Check for Consensus (Bullish keywords from multiple agents)
                is_q_bull = any(w in q_txt for w in ["bullish", "momentum", "buy", "upside", "surge", "positive", "strong"])
                is_r_bull = any(w in r_txt for w in ["support", "low risk", "viable", "bullish", "recovery", "cautious", "moderate", "optimism", "positive", "opportunity"])
                
                # In SIDEWAYS market, we need 2/3 agreement (Quant + Risk)
                # In TRENDING_UP, we can be looser.
                # In TRENDING_DOWN/BLEED, we need 3/3 (nearly impossible).
                if regime == "SIDEWAYS" and not (is_q_bull and is_r_bull):
                    a["action"] = "WATCH"
                    a["analysis"] = f"⚖️ [COUNCIL REJECTED]: Lack of consensus (Quant/Risk disagreement). Promoting to WATCH. {a.get('analysis', '')}"
                elif regime == "BLEED_HARVEST" and not (is_q_bull and is_r_bull):
                    a["action"] = "SKIP"
                    a["analysis"] = f"🛡️ [COUNCIL REJECTED]: High risk in bleed regime. {a.get('analysis', '')}"

            if a:
                # Merge current price if missing
                if 'current_price' not in a: a['current_price'] = s['price']
                if 'ai_score' not in a: a['ai_score'] = compute_ai_score(s, a)
                _display_stock_analysis(s, a, i, TOTAL)
        else:
            # Technical only candidate
            a = None
            _print_scan_header(s, i, TOTAL, False)
            console.print(f"  [dim]⏭  TIER {i+1}: Skipping AI deep-analysis (technical-only candidate)[/dim]")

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

        # Relax RR gate for high-conviction Phase 1 stocks
        _is_high_conviction = float(s.get('composite_score', 0)) >= 0.70
        if _sr_rr < 0.6 and not (_skip_rr_gate or _is_high_conviction):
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

        # Phase B: Deep analysis fallback
        if not a:
            a = {
                "symbol": s['symbol'], "action": "WATCH" if i < 21 else "SKIP",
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
        # Inject meta data for compute_ai_score market boost
        s['nifty_pct_change'] = meta.get('nifty_pct_change', 0.0)
        
        # AI Score and final_rank
        a['ai_score']   = compute_ai_score(s, a)
        
        # ── SIGNAL ENHANCEMENT ───────────────────────────────────────
        a['report_uuid']     = str(uuid.uuid4())
        a['cycle_id']        = cycle_id
        a['regime_tag']      = regime
        # Basic strategy family classification
        if s.get('vol_surge', 0) > 2.5 or s.get('bb_squeeze_breakout'):
            a['strategy_family'] = "BB_BREAKOUT"
        elif s.get('supertrend_flip'):
            a['strategy_family'] = "SUPERTREND_TREND"
        elif s.get('hma_trend') == "UP":
            a['strategy_family'] = "HMA_MOMENTUM"
        else:
            a['strategy_family'] = "MEAN_REVERSION"

        # ── COST & EV GATE (The Real Filter) ──────────────────────────
        # Calculate net Expected Value after ALL costs and slippage
        ev_data = calc_expected_value(a)
        a['ev_data'] = ev_data
        a['net_ev']  = ev_data['net_ev']
        
        # ── v11 PRIORITY GATE (Bypass Legacy Filters) ────────────────
        is_v11 = a.get('v11', False)
        if is_v11:
            # v11 signals have already been vetted for structural edge
            a['ai_score'] = max(a.get('ai_score', 0), 8.0)
            action = "BUY"
            console.print(f"  [bold green]🚀 {s['symbol']} v11 PRIORITY: {a['strategy_v11']} detected. Bypassing legacy gates.[/bold green]")
        else:
            # Legacy indicator-based logic
            is_strategy_whitelisted = any(fam == a['strategy_family'] for fam in whitelisted_families)
            is_high_conviction = float(a.get('ai_score', 0)) >= 7.5


        # ── PROBLEM 4: DYNAMIC AI SCORE GATE ──────────────────────────
        # Use SELF-OPTIMIZATION value if available
        current_min_ai = meta.get("dynamic_min_ai", MIN_AI_SCORE)
        if (CURRENT_VIX and CURRENT_VIX >= 20):
            current_min_ai = max(current_min_ai, MIN_AI_SCORE_BEAR)
        
        action = a.get("action", "SKIP")
        ai_score = a.get("ai_score", 0)
        rr_ratio = a.get("risk_reward_ratio", 0)

        # DECISION REFINEMENT
        if action in ("BUY", "SELL"):
            if ai_score < current_min_ai:
                console.print(f"  [yellow]⏭ {s['symbol']} DOWNGRADED: AI Score {ai_score:.1f} < {current_min_ai} (Gate)[/yellow]")
                action = "WATCH"
            elif rr_ratio < MIN_RR:
                console.print(f"  [yellow]⏭ {s['symbol']} DOWNGRADED: R:R {rr_ratio:.1f} < {MIN_RR}[/yellow]")
                action = "WATCH"
            elif not ev_data['is_viable']:
                console.print(f"  [yellow]⏭ {s['symbol']} REJECTED: Low/Negative Net EV (₹{ev_data['net_ev']})[/yellow]")
                action = "WATCH"
            elif not is_strategy_whitelisted and not is_high_conviction:
                console.print(f"  [yellow]⏭ {s['symbol']} SOFT-REJECTED: {a['strategy_family']} not whitelisted for {regime} (AI {a.get('ai_score',0):.1f} < 7.5)[/yellow]")
                action = "WATCH"
        # ⏰ LATE-SESSION GATE: No new BUY signals after 2:30 PM
        from datetime import datetime
        now_ist = datetime.now()
        is_late_session = (now_ist.hour > 14) or (now_ist.hour == 14 and now_ist.minute >= 30)
        if action == "BUY" and is_late_session:
            console.print(f"  [dim]⏰ {s['symbol']} DOWNGRADED: No new BUY after 2:30 PM ({now_ist.strftime('%H:%M')})[/dim]")
            action = "WATCH"

        # ✔ Ensure ATR is always in output for the executor
        if 'atr' not in a or not a.get('atr'):
            a['atr'] = float(s.get('atr', float(s.get('price', 100)) * 0.015))

        a['action'] = action   # CRITICAL: persist final decision back to dict
        all_stocks.append(a)


        if action == "BUY" or action == "SELL":
            master.append(a)
            # Journal the signal
            _ae = (a.get('entry') or {}).get('ideal_entry')
            entry_p = float(_ae) if _ae is not None else float(s.get('price', 0))
            log_trade_event("SIGNAL_GENERATED", {
                "symbol": s['symbol'], "action": action, 
                "price": entry_p, "net_ev": a['net_ev'],
                "regime": regime, "strategy": a['strategy_family']
            })
            
            # Audio + visual trade alert with entry/exit levels
            _ae = (a.get('entry') or {}).get('ideal_entry')
            entry_p = float(_ae) if _ae is not None else float(s.get('price', 0))
            _at = (a.get('targets') or {}).get('t1')
            target_p = float(_at) if _at is not None else float(s.get('r1', entry_p * 1.01) or entry_p * 1.01)
            _asl = a.get('stop_loss_price')
            sl_p = float(_asl) if _asl is not None else float(s.get('s1', entry_p * 0.985) or entry_p * 0.985)
            send_trade_alert(s['symbol'], action, entry_p, target_p, sl_p,
                             f"EV: ₹{a['net_ev']} | AI: {a['ai_score']:.1f}/10")
        elif action == "WATCH":
            watch_list.append(a)

        # Standard pacing — same 5s as nutana (reduced from batch delay for within-batch)
        time.sleep(3)

    phase3_elapsed = time.time() - phase3_start
    cycle_elapsed  = time.time() - cycle_start

    # ── v11 SIGNAL INJECTION ──────────────────────────────────────────────
    # Merge ORB/VWAP signals into master. Skip if symbol already in master.
    already_in_master = {a.get('symbol') for a in master}
    v11_injected = 0
    for sig in v11_signals:
        sym = sig.get('symbol')
        if sym in already_in_master:
            continue  # Already picked up by regular pipeline
        # Quick cost check
        try:
            ltp_sig = float((sig.get('entry') or {}).get('ideal_entry') or 0)
            t1_sig  = float((sig.get('targets') or {}).get('t1') or 0)
            if ltp_sig > 0 and t1_sig > ltp_sig:
                qty_sig = max(1, int(CAPITAL_PER_TRADE / ltp_sig))
                gross   = (t1_sig - ltp_sig) * qty_sig
                if gross >= 20:  # at least ₹20 gross profit
                    sig['net_ev'] = gross
                    sig['ev_data'] = {'net_ev': gross, 'is_viable': True}
                    master.append(sig)
                    all_stocks.append(sig)
                    already_in_master.add(sym)
                    v11_injected += 1
                    send_trade_alert(sym, "BUY", ltp_sig, t1_sig,
                                     sig['stop_loss_price'],
                                     f"v11 {sig['strategy_v11']} | RR:{sig['risk_reward_ratio']:.1f}")
        except Exception:
            continue

    if v11_injected:
        console.print(f"[bold green]  ✅ v11: {v11_injected} edge signals added to BUY list[/bold green]")

    console.print(
        f"\n   [dim]⏱ Deep Analysis took {_fmt_eta(phase3_elapsed)} "
        f"({phase3_elapsed / max(TOTAL, 1):.1f}s avg/stock) | "

        f"Full cycle so far: {_fmt_eta(cycle_elapsed)}[/dim]"
    )

    # Final Ranking: Prioritize by Net Expected Value (EV)
    master.sort(key=lambda x: x.get('net_ev', 0), reverse=True)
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
if __name__ == "__main__":
    import os as _os
    # ── FULLY AUTONOMOUS MODE (or post-menu fallback) ──────────────────────────
    # Controlled entirely via CLI flags: --loop N --sim --premarket --autonomous
    parser = argparse.ArgumentParser(description="NEXUS SUPER RESEARCHER — Unified Alpha Engine")
    parser.add_argument(
        "--loop", type=int, default=30,
        help="Run every N minutes during market hours (default=30, 0=single run)"
    )
    parser.add_argument(
        "--premarket", action="store_true", default=False,
        help="Start with pre-market context and wait for 9:15 AM IST"
    )
    parser.add_argument(
        "--sim", action="store_true", default=False,
        help="Simulation mode — synthetic data, no API calls"
    )
    parser.add_argument(
        "--sim-secs", type=int, default=60,
        help="Sim cycle interval in seconds (default=60)"
    )
    parser.add_argument(
        "--autonomous", action="store_true", default=False,
        help="Run without any interactive prompts (Full Live Mode)"
    )
    args = parser.parse_args()

    AUTONOMOUS = args.autonomous or os.getenv("NEXUS_AUTONOMOUS", "false").lower() == "true" or os.getenv("NEXUS_COMMAND_MODE", "0") == "1"

    # Simulation mode — fully autonomous, no prompts
    if args.sim:
        run_sim_mode(cycle_secs=args.sim_secs)
        import sys; sys.exit(0)

    # ── INTERACTIVE MENU (only if not autonomous and in a TTY) ────────────────
    _premarket_flag = args.premarket
    if not AUTONOMOUS and sys.stdin.isatty():
        print("\n" + chr(9552)*55)
        print("  NEXUS SUPER RESEARCHER — Mode Selection")
        print(chr(9552)*55)
        print("  [1] 🔴 Live Research  — Real NSE data, AI analysis")
        print("  [2] 🎲 Sim Mode       — Synthetic data, paper trades")
        print("  [3] 📈 Pre-Market     — Global context + wait for 9:15 AM")
        print(chr(9552)*55)
        try:
            choice = input("  Select mode (1/2/3) [default=1]: ").strip() or "1"
            if choice == "2":
                run_sim_mode(cycle_secs=args.sim_secs)
                exit()
            elif choice == "3":
                _premarket_flag = True
        except (EOFError, Exception):
            pass
        print()
    if RICH:
        console.print(Panel.fit(
            "[bold cyan]NEXUS ALPHA RESEARCHER — " + ("AUTONOMOUS" if AUTONOMOUS else "INTERACTIVE") + "[/bold cyan]\n"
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
    _reflect_on_history()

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

    def update_nexus_status(status: str, report_uuid: str = None):
        """Broadcasts researcher status to nexus_state.json for the Executor."""
        try:
            state_file = os.path.join(os.getcwd(), "nexus_state.json")
            state = {}
            if os.path.exists(state_file):
                try:
                    with open(state_file, "r") as f:
                        state = json.load(f)
                except: pass
            state["researcher_status"] = status
            if report_uuid:
                state["last_report_uuid"] = report_uuid
            state["researcher_last_update"] = datetime.now().isoformat()
            
            _tmp = state_file + ".tmp"
            with open(_tmp, "w") as f:
                json.dump(state, f, indent=2)
            os.replace(_tmp, state_file)
        except:
            pass

    # ── MARKET OPEN BELL ──
    play_alert_sound("MARKET_OPEN")
    _nexus_mythos_init()

    cycle = 0
    try:

        while True:
            cycle += 1
            start = time.time()
            update_nexus_status("RUNNING")
            console.print(f"\n[bold cyan]━━━ SCAN CYCLE #{cycle} ━━━[/bold cyan]")
            console.print(f"[dim]💓 Heartbeat: Researcher loop active | IST: {datetime.now().strftime('%H:%M:%S')}[/dim]")

            # ── DAY DNA ASSESSMENT (runs every cycle, instant since cached) ──
            # Works even if started at 11 AM — looks back to 9:15 AM open
            if cycle == 1:
                try:
                    import yfinance as _yf
                    _nd = _yf.download("^NSEI", period="1d", interval="5m", progress=False)
                    if not _nd.empty:
                        _open  = float(_nd['Open'].iloc[0].item() if hasattr(_nd['Open'].iloc[0], 'item') else _nd['Open'].iloc[0])
                        _cur   = float(_nd['Close'].iloc[-1].item() if hasattr(_nd['Close'].iloc[-1], 'item') else _nd['Close'].iloc[-1])
                        _high  = float(_nd['High'].max().item() if hasattr(_nd['High'].max(), 'item') else _nd['High'].max())
                        _low   = float(_nd['Low'].min().item() if hasattr(_nd['Low'].min(), 'item') else _nd['Low'].min())
                        _chg   = ((_cur - _open) / _open) * 100
                        _range = ((_high - _low) / _open) * 100
                        _bars  = len(_nd)
                        _hrs   = round(_bars * 5 / 60, 1)

                        if _chg >= 1.0:
                            _dna = "🟢 BULL DAY"
                            _advice = "Gear 3 active. Chase breakouts. Trailing SL follows profits up."
                        elif _chg <= -1.0:
                            _dna = "🔴 BEAR DAY"
                            _advice = "Outlier Hunt ON. Only green stocks allowed. Zero-Loss protocol armed."
                        elif _range >= 1.5:
                            _dna = "⚡ VOLATILE DAY"
                            _advice = "High ATR. Wider SL, bigger targets. Wait for breakout confirmation."
                        else:
                            _dna = "🟡 SIDEWAYS DAY"
                            _advice = "Mean reversion mode. Buy oversold dips. Quick exits at T1."

                        console.print(f"\n[bold white]{'─'*60}[/bold white]")
                        console.print(f"[bold]  📊 DAY DNA ASSESSMENT[/bold]")
                        console.print(f"[bold]  NIFTY Open: {_open:.0f} → Now: {_cur:.0f} ({_chg:+.2f}%)[/bold]")
                        console.print(f"[bold]  Day Range: {_range:.2f}% | Data: {_hrs}h of market ({_bars} bars)[/bold]")
                        console.print(f"[bold]  Verdict: {_dna}[/bold]")
                        console.print(f"[dim]  Strategy: {_advice}[/dim]")
                        console.print(f"[bold white]{'─'*60}[/bold white]\n")
                except Exception as _e:
                    console.print(f"[dim]Day DNA assessment skipped: {_e}[/dim]")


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

            # ── MOMENTUM OVERRIDE ───────────────────────────────────────
            # Promote WATCH list items to BUY if they show extreme surging momentum
            promoted_from_watch = []
            for w in watch_list:
                sym = w.get("symbol")
                # Find if this symbol is surging in momentum plays
                m_play = next((m for m in momentum_plays if m['symbol'] == sym), None)
                if m_play and m_play.get('direction') == "BUY":
                    # GATE: Surging + Volume > 2x + AI > 5.0
                    if m_play.get('pct_change', 0) > 3.0 and m_play.get('volume_ratio', 1) > 2.0 and w.get('ai_score', 0) >= 5.0:
                        w["action"] = "BUY"
                        w["signal_direction"] = "BUY"
                        w["momentum_override"] = True
                        promoted_from_watch.append(w)
                        console.print(f"[bold magenta]🚀 MOMENTUM PROMOTION: {sym} promoted to BUY (Surge Detected)[/bold magenta]")

            # Separate BUY and SELL candidates
            buy_list  = [s for s in master if s.get("action") == "BUY" or s.get("signal_direction") == "BUY"]
            buy_list += promoted_from_watch # Add promoted items
            buy_list += momentum_candidates # Add quick momentum scanner items
            
            sell_list = [s for s in master if s.get("action") == "SELL" or s.get("signal_direction") == "SELL"]

            # Unified de-duplication gate
            _seen = set()
            def _unique(lst):
                res = []
                for item in lst:
                    s = item.get("symbol")
                    if s and s not in _seen:
                        _seen.add(s)
                        res.append(item)
                return res

            unique_buy   = _unique(buy_list)
            unique_sell  = _unique(sell_list)
            unique_watch = _unique(watch_list)
            unique_mom   = _unique(momentum_candidates)
            
            _report_data = {
                "report_uuid":  str(uuid.uuid4()),
                "timestamp_ms": int(time.time() * 1000),
                "generated_at": datetime.now().isoformat(),
                "cycle":        cycle,
                "regime":       regime,
                "market_meta":  meta,
                "vix":          CURRENT_VIX,
                "pcr":          CURRENT_PCR,
                "trading_mode": trading_mode,
                "algorithm_profile": algo_profile,
                "news_sentinel": news_sentinel,
                "summary": {
                    "total_analysed": len(all_stocks),
                    "buy_count":      len(unique_buy),
                    "sell_count":     len(unique_sell),
                    "watch_count":    len(unique_watch),
                    "momentum_count": len(unique_mom),
                },
                "buy_candidates":  sanitize(unique_buy),
                "sell_candidates": sanitize(unique_sell),
                "watch_list":     sanitize(unique_watch),
                "momentum_candidates": sanitize(unique_mom),
                "all_stocks_summary": [s.get("symbol") for s in all_stocks[:50]], # compact summary
            }
            # Compute next_run_at (for TUI countdown display)
            from datetime import timezone as _tz
            _next_run = datetime.now(_tz.utc) + timedelta(minutes=(args.loop if args.loop > 0 else 0))
            _report_data["next_run_at"] = _next_run.isoformat()

            report = _report_data  # keep reference for EOD summary below
            # Atomic write: write to .tmp then os.replace → executor reads complete files only
            _tmp = REPORT_FILE + ".tmp"
            with open(_tmp, "w") as f:
                json.dump(_report_data, f, indent=4)
            os.replace(_tmp, REPORT_FILE)
            update_nexus_status("IDLE", _report_data["report_uuid"])

            elapsed = time.time() - start
            buy_n   = len(buy_list)
            sell_n  = len(sell_list)
            watch_n = len(watch_list)
            mom_n   = len(momentum_candidates)

            # ── NEXUS ALPHA: Print OpenAI cost summary each cycle ─────────────────
            _cost = get_session_cost()
            console.print(
                f"\n[bold cyan]💰 OpenAI Cost: ₹{_cost['total_cost_inr']:.2f} this session | "
                f"T0 filtered: {_cost['tier0_filtered']} | "
                f"Cache hits: {_cost['cache_hits']} | "
                f"Saved vs old: ₹{_cost['saved_inr']:.0f}[/bold cyan]"
            )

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
                if os.getenv("PAPER_TRADING","false").lower() == "true":
                    console.print("[cyan]📝 Paper mode — market closed but continuing loop.[/cyan]")
                else:
                    console.print("[yellow]Market closed. Stopping loop.[/yellow]")
                    break

            # ── BETWEEN-CYCLE: Quick news sentinel + momentum scans ──
            # While waiting for next full cycle, do quick checks every 2 minutes
            loop_wait = args.loop * 60
            quick_interval = 120  # 2-minute quick checks
            waited = 0
            console.print(f"\n[bold cyan]⏰ Next full scan in {args.loop} min.[/bold cyan] [dim]Quick news+momentum checks every 2 min.[/dim]")
            
            try:
                while waited < loop_wait:
                    # Inner 1-minute countdown for user visibility
                    for _ in range(2): # quick_interval is 120s = 2 * 60s
                        if waited >= loop_wait: break
                        time.sleep(60)
                        waited += 60
                        remaining = (loop_wait - waited) // 60
                        if remaining > 0 and waited < loop_wait:
                            console.print(f"[dim]   ⏳ {remaining} min to next scan...[/dim]")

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
    finally:
        update_nexus_status("IDLE")
