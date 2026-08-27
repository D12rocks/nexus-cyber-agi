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
from datetime import datetime, timedelta
from google import genai
from google.genai import types
from dotenv import load_dotenv
from collections import defaultdict

# ═══════════════════════════════════════════════════════════════════════
#  NEXUS ALPHA RESEARCHER v5.2 — AGENTIC INTELLIGENCE ENGINE
#  14-Indicator Suite | SuperTrend | Relative Strength | Multi-Timeframe
#  Strict Quality Filtering | Agentic Loop | next_best Pool
#  ET + Moneycontrol + 8 Brokers | Parallel News | ZERO approval bias
# ═══════════════════════════════════════════════════════════════════════

try:
    from rich.console import Console
    from rich.table import Table
    from rich.panel import Panel
    from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn
    from rich import box
    RICH = True
    console = Console()
except ImportError:
    RICH = False
    class _C:
        def print(self, *a, **kw):
            import re; print(re.sub(r'\[.*?\]', '', str(a[0]) if a else ""))
        def rule(self, t="", **kw): print(f"\n{'═'*60} {t} {'═'*60}")
    console = _C()

# ═══════════════════════════════════════════════════════════════════════
#  CONFIG & AUTH
# ═══════════════════════════════════════════════════════════════════════
load_dotenv()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
if not GEMINI_API_KEY:
    console.print("[bold red]❌ GEMINI_API_KEY not found in .env[/bold red]"); exit()

client = genai.Client(api_key=GEMINI_API_KEY)
REPORT_FILE        = "nutana_alpha_report.json"
TRADE_HISTORY_FILE = "nexus_trade_history.json"
LEARNING_FILE      = "nexus_learning_weights.json"

THEMATIC_WATCHLIST = [
    "ONGC.NS", "HAL.NS", "BEL.NS", "MAZDOCK.NS",
    "BDL.NS", "BEML.NS", "COCHINSHIP.NS", "SWIGGY.NS", "JWL.NS", "IRCON.NS"
]

# Global NIFTY history — fetched once, reused for relative strength
NIFTY_HIST = None

# ═══════════════════════════════════════════════════════════════════════
#  ADAPTIVE CONFIG
# ═══════════════════════════════════════════════════════════════════════
DEFAULT_W = {
    "W_VOLUME": 0.18, "W_MOMENTUM": 0.18, "W_TREND": 0.15,
    "W_MEAN_REVERSION": 0.12, "W_FUNDAMENTALS": 0.12, "W_NEWS_CHATTER": 0.05,
    "W_FIBONACCI": 0.08, "W_STOCHASTIC": 0.06, "W_MONEY_FLOW": 0.06,
}

CONFIG = {
    **DEFAULT_W,
    "MAX_MARKET_CAP_CR": 50000,
    "MIN_VOLUME_SURGE": 1.3,
    "MIN_LIQUIDITY_CR": 0.1,
    "TOP_CANDIDATES": 21,          # feed 21 to Gemini
    "NEXT_BEST_POOL": 10,          # next_best pool size for pyramid/reinvest
    "MIN_COMPOSITE_SCORE": 0.35,   # tighter quality gate vs v3.1's 0.25
    "MIN_RELATIVE_STRENGTH": -2.0, # stock must not underperform NIFTY by more than -2%
    "GEMINI_BATCH_SIZE": 5,
    "GEMINI_BATCH_DELAY": 8,
    "GEMINI_RETRY_DELAY": 65,
    "GEMINI_MAX_RETRIES": 3,
}

# ═══════════════════════════════════════════════════════════════════════
#  AUTO-LEARNING ENGINE
# ═══════════════════════════════════════════════════════════════════════
def load_learned_weights():
    try:
        if os.path.exists(LEARNING_FILE):
            with open(LEARNING_FILE) as f:
                for k, v in json.load(f).items():
                    if k in CONFIG: CONFIG[k] = v
            console.print("[dim]🧠 Loaded learned weights.[/dim]")
            return True
    except: pass
    return False

def analyze_and_learn():
    """Adjusts weights based on which sub-scores correlated with wins."""
    try:
        if not os.path.exists(TRADE_HISTORY_FILE): return
        with open(TRADE_HISTORY_FILE) as f: history = json.load(f)
        if len(history) < 10: return

        wins   = [t for t in history if t.get("outcome") == "WIN"  and "sub_scores" in t]
        losses = [t for t in history if t.get("outcome") == "LOSS" and "sub_scores" in t]
        if not wins or not losses: return

        all_keys = set()
        win_avgs, loss_avgs = {}, {}
        for t in wins:
            for k, v in t.get("sub_scores", {}).items():
                all_keys.add(k)
                if isinstance(v, (int, float)):
                    win_avgs.setdefault(k, []).append(v)
        for t in losses:
            for k, v in t.get("sub_scores", {}).items():
                if isinstance(v, (int, float)):
                    loss_avgs.setdefault(k, []).append(v)

        for k in all_keys:
            wa = np.mean(win_avgs.get(k, [0.5]))
            la = np.mean(loss_avgs.get(k, [0.5]))
            ck = f"W_{k.upper()}"
            if ck in CONFIG:
                base = DEFAULT_W.get(ck, 0.10)
                adj  = base * min(max((wa - la) * 2, -0.3), 0.3)
                CONFIG[ck] = max(0.02, base + adj)

        wk = [k for k in CONFIG if k.startswith("W_")]
        total = sum(CONFIG[k] for k in wk)
        for k in wk: CONFIG[k] /= total

        with open(LEARNING_FILE, "w") as f:
            json.dump({k: CONFIG[k] for k in wk}, f, indent=2)
        console.print(f"[dim]🧠 Auto-learned from {len(history)} trades.[/dim]")
    except Exception as e:
        console.print(f"[dim]⚠️ Learning: {e}[/dim]")

# ═══════════════════════════════════════════════════════════════════════
#  NOTIFICATION
# ═══════════════════════════════════════════════════════════════════════
def send_notification(title, msg):
    try:
        import platform
        if platform.system() == "Darwin":
            subprocess.run(["osascript", "-e", f'display notification "{msg}" with title "{title}"'],
                           check=False, capture_output=True)
        elif platform.system() == "Linux":
            subprocess.run(["notify-send", title, msg], check=False, capture_output=True)
    except: pass

# ═══════════════════════════════════════════════════════════════════════
#  MARKET REGIME DETECTOR
# ═══════════════════════════════════════════════════════════════════════
def fetch_nifty_history():
    """Fetch NIFTY once at startup for relative-strength calculations."""
    global NIFTY_HIST
    try:
        NIFTY_HIST = yf.Ticker("^NSEI").history(period="1mo")
        console.print(f"[dim]📡 NIFTY hist loaded ({len(NIFTY_HIST)} bars).[/dim]")
    except Exception as e:
        console.print(f"[dim]⚠️ NIFTY fetch failed: {e}[/dim]")
        NIFTY_HIST = None

def detect_market_regime():
    console.print("[bold cyan]📡 Detecting Market Regime from NIFTY 50...[/bold cyan]")
    try:
        hist  = yf.Ticker("^NSEI").history(period="3mo")
        if len(hist) < 40: return "RANGING", {}
        close = hist['Close']; cur = close.iloc[-1]
        adx   = _calc_adx(hist, 14)
        sma20 = close.rolling(20).mean().iloc[-1]
        sma50 = close.rolling(50).mean().iloc[-1]
        s20   = close.rolling(20).mean().dropna()
        slope = (s20.iloc[-1] - s20.iloc[-10]) / s20.iloc[-10] * 100 if len(s20) >= 10 else 0
        nifty_rsi = calc_rsi(hist)
        nifty_chg = ((cur - close.iloc[-2]) / close.iloc[-2]) * 100

        regime = "RANGING"
        if adx > 25:
            if cur > sma20 > sma50 and slope > 0.5:  regime = "TRENDING_UP"
            elif cur < sma20 < sma50 and slope < -0.5: regime = "TRENDING_DOWN"

        if regime == "TRENDING_UP":
            CONFIG["W_MOMENTUM"] *= 1.2; CONFIG["W_TREND"] *= 1.2
        elif regime == "TRENDING_DOWN":
            CONFIG["W_MEAN_REVERSION"] *= 1.3; CONFIG["W_FUNDAMENTALS"] *= 1.2

        wk = [k for k in CONFIG if k.startswith("W_")]; t = sum(CONFIG[k] for k in wk)
        for k in wk: CONFIG[k] /= t

        meta = {"adx": round(adx, 1), "slope": round(slope, 2), "nifty_rsi": round(nifty_rsi, 1),
                "nifty_change": round(nifty_chg, 2), "nifty": round(cur, 2)}
        console.print(f"   ADX: {adx:.1f} | Slope: {slope:.2f}% | RSI: {nifty_rsi:.1f} | Regime: [bold]{regime}[/bold]")
        return regime, meta
    except Exception as e:
        console.print(f"   [red]Failed: {e}[/red]"); return "RANGING", {}

# ═══════════════════════════════════════════════════════════════════════
#  SECTOR MOMENTUM
# ═══════════════════════════════════════════════════════════════════════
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
            if len(hist) < 10: continue
            c   = hist['Close']
            p5  = ((c.iloc[-1] - c.iloc[-5]) / c.iloc[-5]) * 100 if len(c) >= 5 else 0
            p20 = ((c.iloc[-1] - c.iloc[0])  / c.iloc[0])  * 100
            results[sector] = {"momentum": p5 * 0.6 + p20 * 0.4, "p5": round(p5, 1), "p20": round(p20, 1)}
        except: continue

    ranked = sorted(results.items(), key=lambda x: x[1]["momentum"], reverse=True)
    for rank, (sec, d) in enumerate(ranked):
        d["score"] = max(0.1, 1.0 - rank * 0.08)
    SECTOR_SCORES = {s: d["score"] for s, d in results.items()}

    if RICH and ranked:
        t = Table(title="Sector Momentum", box=box.SIMPLE)
        t.add_column("#", width=3); t.add_column("Sector", width=22)
        t.add_column("5D", justify="right"); t.add_column("20D", justify="right")
        for r, (s, d) in enumerate(ranked[:8]):
            col = "green" if d["momentum"] > 0 else "red"
            t.add_row(str(r+1), s, f"[{col}]{d['p5']:+.1f}%[/{col}]", f"[{col}]{d['p20']:+.1f}%[/{col}]")
        console.print(t)

def get_sector_score(sector):
    return SECTOR_SCORES.get(sector, 0.5)

# ═══════════════════════════════════════════════════════════════════════
#  CORE INDICATOR SUITE (14 indicators)
# ═══════════════════════════════════════════════════════════════════════
def calc_rsi(data, periods=14):
    d  = data['Close'].diff(); u = d.clip(lower=0); dn = -d.clip(upper=0)
    mu = u.ewm(com=periods-1, adjust=True, min_periods=periods).mean()
    md = dn.ewm(com=periods-1, adjust=True, min_periods=periods).mean()
    rsi = 100 - (100 / (1 + mu / md))
    return rsi.iloc[-1] if not rsi.empty and not pd.isna(rsi.iloc[-1]) else 50

def calc_macd(close, f=12, s=26, sig=9):
    ef  = close.ewm(span=f, adjust=False).mean()
    es  = close.ewm(span=s, adjust=False).mean()
    ml  = ef - es; sl = ml.ewm(span=sig, adjust=False).mean(); h = ml - sl
    cross = "NONE"
    if len(ml) > 1:
        if ml.iloc[-1] > sl.iloc[-1] and ml.iloc[-2] <= sl.iloc[-2]: cross = "BULLISH"
        elif ml.iloc[-1] < sl.iloc[-1] and ml.iloc[-2] >= sl.iloc[-2]: cross = "BEARISH"
    return {"histogram": h.iloc[-1], "crossover": cross}

def calc_bb(close, p=20, sd=2):
    sma = close.rolling(p).mean(); std = close.rolling(p).std()
    u   = sma + std*sd; l = sma - std*sd
    bw  = ((u.iloc[-1] - l.iloc[-1]) / sma.iloc[-1]) * 100
    pb  = (close.iloc[-1] - l.iloc[-1]) / (u.iloc[-1] - l.iloc[-1]) if (u.iloc[-1] - l.iloc[-1]) > 0 else 0.5
    return {"pct_b": pb, "bandwidth": bw, "squeeze": bw < 4.0}

def _calc_adx(hist, p=14):
    h, l, c = hist['High'], hist['Low'], hist['Close']
    pd_  = h.diff(); md = l.diff().apply(lambda x: -x)
    pd_[pd_ < 0] = 0; md[md < 0] = 0
    pd_  = pd_.where(pd_ > md, 0); md = md.where(md > pd_, 0)
    tr   = pd.concat([h-l, (h-c.shift(1)).abs(), (l-c.shift(1)).abs()], axis=1).max(axis=1)
    atr  = tr.rolling(p).mean()
    pdi  = 100*(pd_.rolling(p).mean()/atr); mdi = 100*(md.rolling(p).mean()/atr)
    dx   = 100*((pdi-mdi).abs()/(pdi+mdi+1e-10)); adx = dx.rolling(p).mean()
    return adx.iloc[-1] if not pd.isna(adx.iloc[-1]) else 0

def calc_adx_full(hist, p=14):
    h, l, c = hist['High'], hist['Low'], hist['Close']
    pd_  = h.diff(); md = l.diff().apply(lambda x: -x)
    pd_[pd_ < 0] = 0; md[md < 0] = 0
    pd_  = pd_.where(pd_ > md, 0); md = md.where(md > pd_, 0)
    tr   = pd.concat([h-l, (h-c.shift(1)).abs(), (l-c.shift(1)).abs()], axis=1).max(axis=1)
    atr  = tr.rolling(p).mean()
    pdi  = 100*(pd_.rolling(p).mean()/atr); mdi = 100*(md.rolling(p).mean()/atr)
    dx   = 100*((pdi-mdi).abs()/(pdi+mdi+1e-10)); adx = dx.rolling(p).mean()
    av   = adx.iloc[-1] if not pd.isna(adx.iloc[-1]) else 0
    return {"adx": av, "plus_di": pdi.iloc[-1] if not pd.isna(pdi.iloc[-1]) else 0,
            "minus_di": mdi.iloc[-1] if not pd.isna(mdi.iloc[-1]) else 0,
            "trend_strength": "STRONG" if av > 25 else "WEAK" if av < 20 else "MODERATE"}

def calc_obv(hist):
    c, v = hist['Close'], hist['Volume']
    obv  = [0.0]
    for i in range(1, len(c)):
        if c.iloc[i] > c.iloc[i-1]:   obv.append(obv[-1] + v.iloc[i])
        elif c.iloc[i] < c.iloc[i-1]: obv.append(obv[-1] - v.iloc[i])
        else:                          obv.append(obv[-1])
    obv  = pd.Series(obv, index=hist.index)
    osma = obv.rolling(10).mean()
    ou   = obv.iloc[-1] > osma.iloc[-1]; pu = c.iloc[-1] > c.rolling(10).mean().iloc[-1]
    if ou and pu:       return "CONFIRMING_UP"
    elif not ou and not pu: return "CONFIRMING_DOWN"
    elif ou and not pu: return "BULLISH_DIVERGENCE"
    return "BEARISH_DIVERGENCE"

def calc_atr(hist, p=14):
    tr = pd.concat([hist['High']-hist['Low'],
                    (hist['High']-hist['Close'].shift(1)).abs(),
                    (hist['Low'] -hist['Close'].shift(1)).abs()], axis=1).max(axis=1)
    a  = tr.rolling(p).mean().iloc[-1]
    return {"atr": a, "atr_pct": (a / hist['Close'].iloc[-1]) * 100}

def calc_sr(hist, lb=20):
    h   = hist['High'].iloc[-lb:]; l = hist['Low'].iloc[-lb:]; cur = hist['Close'].iloc[-1]
    piv = (h.max() + l.min() + cur) / 3
    r1  = (2*piv) - l.min(); s1 = (2*piv) - h.max()
    r2  = piv + (h.max() - l.min()); s2 = piv - (h.max() - l.min())
    up  = ((r1-cur)/cur)*100; dn = ((cur-s1)/cur)*100
    return {"r1": r1, "r2": r2, "s1": s1, "s2": s2, "rr": up/(dn+0.01)}

def calc_vwap(hist):
    tp  = (hist['High']+hist['Low']+hist['Close'])/3
    vw  = (tp*hist['Volume']).cumsum() / hist['Volume'].cumsum()
    cur = hist['Close'].iloc[-1]; vv = vw.iloc[-1]
    return {"vwap": vv, "above": cur > vv, "dist_pct": ((cur-vv)/vv)*100}

def calc_fibonacci(hist, lb=20):
    high = hist['High'].iloc[-lb:].max(); low = hist['Low'].iloc[-lb:].min()
    cur  = hist['Close'].iloc[-1]; diff = high - low
    if diff <= 0: return {"fib_pos": 0.5, "near_key": False}
    pos  = (high - cur) / diff
    near = any(abs(pos - f) < 0.05 for f in [0.382, 0.5, 0.618])
    return {"fib_pos": round(pos, 3), "near_key": near, "swing_h": high, "swing_l": low}

def calc_stochastic(hist, k_p=14, d_p=3):
    lmin = hist['Low'].rolling(k_p).min(); hmax = hist['High'].rolling(k_p).max()
    k    = 100 * ((hist['Close'] - lmin) / (hmax - lmin + 1e-10))
    d    = k.rolling(d_p).mean()
    kv   = k.iloc[-1] if not pd.isna(k.iloc[-1]) else 50
    dv   = d.iloc[-1] if not pd.isna(d.iloc[-1]) else 50
    cross = "NONE"
    if len(k) > 1:
        if k.iloc[-1] > d.iloc[-1] and k.iloc[-2] <= d.iloc[-2]: cross = "BULLISH"
        elif k.iloc[-1] < d.iloc[-1] and k.iloc[-2] >= d.iloc[-2]: cross = "BEARISH"
    zone  = "OVERBOUGHT" if kv > 80 else "OVERSOLD" if kv < 20 else "NEUTRAL"
    return {"k": kv, "d": dv, "cross": cross, "zone": zone}

def calc_mfi(hist, p=14):
    tp  = (hist['High']+hist['Low']+hist['Close'])/3
    mf  = tp * hist['Volume']; td = tp.diff()
    pf  = mf.where(td > 0, 0); nf = mf.where(td < 0, 0)
    ps  = pf.rolling(p).sum(); ns = nf.rolling(p).sum()
    mfi = 100 - (100 / (1 + ps / (ns + 1e-10)))
    v   = mfi.iloc[-1] if not pd.isna(mfi.iloc[-1]) else 50
    return {"mfi": v, "zone": "OVERBOUGHT" if v > 80 else "OVERSOLD" if v < 20 else "NEUTRAL"}

def calc_hma(close, period=14):
    half = int(period/2); sqrt = int(np.sqrt(period))
    w    = np.arange(1, half+1)
    wma_h = close.rolling(half).apply(lambda x: np.dot(x, w)/w.sum(), raw=True)
    w2    = np.arange(1, period+1)
    wma_f = close.rolling(period).apply(lambda x: np.dot(x, w2)/w2.sum(), raw=True)
    raw   = (wma_h * 2) - wma_f
    w3    = np.arange(1, sqrt+1)
    hma   = raw.rolling(sqrt).apply(lambda x: np.dot(x, w3)/w3.sum(), raw=True)
    return hma.iloc[-1] if not pd.isna(hma.iloc[-1]) else close.iloc[-1]

def calc_delivery_proxy(hist):
    last = hist.iloc[-1]
    body = abs(last['Close'] - last['Open']); rng = last['High'] - last['Low']
    br   = body / rng if rng > 0 else 0.5
    vr   = last['Volume'] / (hist['Volume'].mean() + 1)
    return round(min(br * 0.6 + min(vr/3, 0.4), 1.0), 3)

# ─── NEW v5.0: SuperTrend ───────────────────────────────────────────────
def calc_supertrend(hist, period=10, multiplier=3):
    """SuperTrend indicator — directional bias, no extra downloads."""
    if len(hist) < period + 5:
        return {"direction": "UP", "flip": False, "value": hist['Close'].iloc[-1]}
    try:
        tr   = pd.concat([hist['High']-hist['Low'],
                           (hist['High']-hist['Close'].shift(1)).abs(),
                           (hist['Low'] -hist['Close'].shift(1)).abs()], axis=1).max(axis=1)
        atr  = tr.rolling(period).mean()
        hl2  = (hist['High'] + hist['Low']) / 2
        f_up = hl2 + multiplier * atr
        f_lo = hl2 - multiplier * atr

        st_up = f_up.copy(); st_lo = f_lo.copy()
        direction = pd.Series(1, index=hist.index)

        for i in range(1, len(hist)):
            if pd.isna(f_up.iloc[i]) or pd.isna(f_lo.iloc[i]):
                direction.iloc[i] = direction.iloc[i-1]; continue
            st_up.iloc[i] = min(f_up.iloc[i], st_up.iloc[i-1]) if hist['Close'].iloc[i-1] <= st_up.iloc[i-1] else f_up.iloc[i]
            st_lo.iloc[i] = max(f_lo.iloc[i], st_lo.iloc[i-1]) if hist['Close'].iloc[i-1] >= st_lo.iloc[i-1] else f_lo.iloc[i]
            if hist['Close'].iloc[i] > st_up.iloc[i-1]:   direction.iloc[i] = 1
            elif hist['Close'].iloc[i] < st_lo.iloc[i-1]: direction.iloc[i] = -1
            else:                                           direction.iloc[i] = direction.iloc[i-1]

        cur_dir  = direction.iloc[-1]
        prev_dir = direction.iloc[-2] if len(direction) > 1 else cur_dir
        val      = st_lo.iloc[-1] if cur_dir == 1 else st_up.iloc[-1]
        return {"direction": "UP" if cur_dir == 1 else "DOWN",
                "flip": cur_dir != prev_dir, "value": round(float(val), 2)}
    except:
        return {"direction": "UP", "flip": False, "value": hist['Close'].iloc[-1]}

# ─── NEW v5.0: Relative Strength vs NIFTY ──────────────────────────────
def calc_relative_strength(stock_hist):
    """RS = stock 5-day return minus NIFTY 5-day return."""
    try:
        if NIFTY_HIST is None or len(stock_hist) < 5: return 0.0
        s5 = (stock_hist['Close'].iloc[-1] / stock_hist['Close'].iloc[-5] - 1) * 100
        n5 = (NIFTY_HIST['Close'].iloc[-1] / NIFTY_HIST['Close'].iloc[-5] - 1) * 100
        return round(s5 - n5, 2)
    except: return 0.0

# ─── NEW v5.0: Weekly Trend ─────────────────────────────────────────────
def calc_weekly_trend(hist):
    """Derive weekly trend from daily data — no extra download."""
    try:
        if len(hist) < 10: return "NEUTRAL"
        close  = hist['Close']
        w_last = close.iloc[-1]; w_prev = close.iloc[-5]
        w_chg  = (w_last - w_prev) / w_prev * 100
        if w_chg > 1.0:  return "BULLISH"
        if w_chg < -1.0: return "BEARISH"
        return "NEUTRAL"
    except: return "NEUTRAL"

# ═══════════════════════════════════════════════════════════════════════
#  COMPOSITE SCORING — 9 WEIGHTED DIMENSIONS
# ═══════════════════════════════════════════════════════════════════════
def compute_composite(ind):
    sc = {}

    # Volume — normalise at 2x so a stock with 2x avg vol scores 1.0 (not 5x)
    vs = min(ind.get("vol_surge", 1.0) / 2.0, 1.0)
    obv = ind.get("obv", "")
    if obv == "BULLISH_DIVERGENCE":  vs = min(vs+0.2, 1.0)
    elif obv == "BEARISH_DIVERGENCE": vs = max(vs-0.2, 0.0)
    sc["volume"] = vs

    # Momentum
    rsi = ind.get("rsi", 50)
    rs  = 0.8 if 40<=rsi<=65 else 0.9 if 30<=rsi<40 else 0.5 if 65<rsi<=75 else 0.1 if rsi>75 else 0.6
    mh  = ind.get("macd_hist", 0); mc = ind.get("macd_cross", "NONE")
    ms  = 1.0 if (mh>0 and mc=="BULLISH") else 0.7 if mh>0 else 0.1 if mc=="BEARISH" else 0.5
    pc  = ind.get("pct_change", 0)
    ps  = 0.8 if 0.5<=pc<=4 else 0.4 if pc>4 else 0.6 if -2<=pc<0 else 0.2 if pc<-4 else 0.5
    sc["momentum"] = rs*0.4 + ms*0.4 + ps*0.2

    # Trend (SuperTrend adds conviction)
    adx = ind.get("adx", 0); pdi = ind.get("plus_di", 0); mdi = ind.get("minus_di", 0)
    ts  = 0.9 if (adx>25 and pdi>mdi) else 0.1 if (adx>25 and mdi>pdi) else 0.4 if adx<20 else 0.5
    if ind.get("bb_squeeze"):  ts = min(ts+0.15, 1.0)
    if ind.get("supertrend_dir") == "UP": ts = min(ts+0.1, 1.0)
    if ind.get("supertrend_flip"):         ts = min(ts+0.15, 1.0)  # fresh breakout signal
    pvsma = ind.get("price_vs_sma20", 0)
    if 0 < pvsma < 5: ts = min(ts+0.1, 1.0)
    sc["trend"] = ts

    # Mean Reversion
    vd = ind.get("vwap_dist", 0)
    sc["mean_reversion"] = 0.8 if -3<=vd<=-0.5 else 0.6 if vd<-3 else 0.6 if 0<=vd<=2 else 0.2 if vd>3 else 0.5

    # Fundamentals
    fs = 0.5; fc = 0; ft = 0
    for key, tests in [("trailing_pe",  [(lambda x: 5<x<25, 0.8), (lambda x: x<50, 0.5)]),
                       ("roe",          [(lambda x: x>0.15, 0.9), (lambda x: x>0.10, 0.7), (lambda x: x>0, 0.4)]),
                       ("debt_to_equity",[(lambda x: x<50, 0.9), (lambda x: x<100, 0.6)]),
                       ("profit_margins",[(lambda x: x>0.15, 0.9), (lambda x: x>0.05, 0.6)])]:
        v = ind.get(key, 'N/A')
        if v and v != 'N/A':
            v = float(v); matched = False
            for test, score in tests:
                if test(v): ft += score; matched = True; break
            if not matched: ft += 0.2
            fc += 1
    if fc > 0: fs = ft / fc
    sc["fundamentals"] = fs

    sc["news_chatter"] = 0.5

    # Fibonacci
    fp = ind.get("fib_pos", 0.5); nk = ind.get("near_key_fib", False)
    sc["fibonacci"] = 0.8 if (nk and 0.3<fp<0.7) else 0.7 if fp>0.8 else 0.3 if fp<0.2 else 0.5

    # Stochastic
    sz = ind.get("stoch_zone", "NEUTRAL"); scr = ind.get("stoch_cross", "NONE")
    sc["stochastic"] = 0.9 if (sz=="OVERSOLD" and scr=="BULLISH") else 0.8 if sz=="OVERSOLD" else 0.2 if sz=="OVERBOUGHT" else 0.5

    # Money Flow
    mfi = ind.get("mfi", 50); mz = ind.get("mfi_zone", "NEUTRAL")
    sc["money_flow"] = 0.8 if mz=="OVERSOLD" else 0.2 if mz=="OVERBOUGHT" else 0.65 if mfi>50 else 0.4

    comp = sum(sc[k] * CONFIG.get(f"W_{k.upper()}", 0) for k in sc)
    return {"composite": round(comp, 4), "sub_scores": {k: round(v, 3) for k, v in sc.items()}}

# ═══════════════════════════════════════════════════════════════════════
#  SECTOR GUARD
# ═══════════════════════════════════════════════════════════════════════
SECTOR_MAP = {}
def get_sector(ticker, info=None):
    s = ticker.replace(".NS","")
    if s not in SECTOR_MAP:
        SECTOR_MAP[s] = info.get('sector', 'Unknown') if info else 'Unknown'
    return SECTOR_MAP[s]

def diversify(cands, max_per=3):
    counts = defaultdict(int); out = []
    for c in cands:
        s = c.get('sector', 'Unknown')
        if counts[s] < max_per: out.append(c); counts[s] += 1
    return out

def check_correlations(symbols, threshold=0.85):
    if len(symbols) < 2: return []
    try:
        data = yf.download([f"{s}.NS" for s in symbols], period="1mo", progress=False)['Close']
        if data.empty: return []
        corr = data.pct_change().dropna().corr(); pairs = []
        for i in range(len(symbols)):
            for j in range(i+1, len(symbols)):
                ci, cj = f"{symbols[i]}.NS", f"{symbols[j]}.NS"
                if ci in corr.columns and cj in corr.columns:
                    cv = corr.loc[ci, cj]
                    if abs(cv) > threshold: pairs.append((symbols[i], symbols[j], round(cv, 3)))
        return pairs
    except: return []

# ═══════════════════════════════════════════════════════════════════════
#  FETCH NIFTY 500
# ═══════════════════════════════════════════════════════════════════════
def fetch_nifty500():
    console.print("[bold cyan]🌐 Fetching Nifty 500...[/bold cyan]")
    hdr  = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
            "Accept": "text/html,*/*;q=0.8", "Accept-Language": "en-US,en;q=0.5",
            "Connection": "keep-alive", "Upgrade-Insecure-Requests": "1"}
    sess = requests.Session(); sess.headers.update(hdr)
    for label, base, csv in [
        ("NiftyIndices", "https://www.niftyindices.com",
         "https://www.niftyindices.com/IndexConstituent/ind_nifty500list.csv"),
        ("NSE Archives", "https://www.nseindia.com",
         "https://archives.nseindia.com/content/indices/ind_nifty500list.csv"),
    ]:
        for att in range(3):
            try:
                sess.get(base, timeout=10); time.sleep(1)
                r = sess.get(csv, timeout=10)
                if r.status_code == 200 and "Symbol" in r.text:
                    df = pd.read_csv(io.StringIO(r.text))
                    tickers = [f"{s}.NS" for s in df['Symbol']]
                    console.print(f"[green]✅ Downloaded {len(tickers)} stocks from {label}.[/green]")
                    return list(set(tickers + THEMATIC_WATCHLIST))
            except:
                console.print(f"   [yellow]⚠️ {label} retry ({att+1}/3)...[/yellow]"); time.sleep(2)
    console.print("[red]❌ Both sources failed. Using watchlist.[/red]")
    return THEMATIC_WATCHLIST

# ═══════════════════════════════════════════════════════════════════════
#  PHASE 1: FAST SCAN — history-only, no .info, parallelised
# ═══════════════════════════════════════════════════════════════════════
def fast_scan(ticker):
    """History-only scan. SuperTrend and RS included. No .info call."""
    try:
        hist = yf.Ticker(ticker).history(period="1mo")
        if len(hist) < 20: return None

        lc   = float(hist['Close'].iloc[-1]); pc = float(hist['Close'].iloc[-2])
        v2d  = float(hist['Volume'].iloc[-2:].mean())
        vp   = float(hist['Volume'].iloc[:-2].mean()) if len(hist) > 2 else 1
        vs   = v2d / (vp + 1)
        pct  = ((lc - pc) / pc) * 100
        rsi  = calc_rsi(hist)
        sma20 = float(hist['Close'].rolling(20).mean().iloc[-1])
        pvsma = ((lc - sma20) / sma20) * 100

        macd       = calc_macd(hist['Close'])
        bb         = calc_bb(hist['Close'])
        adx        = calc_adx_full(hist)
        obv        = calc_obv(hist)
        atr        = calc_atr(hist)
        sr         = calc_sr(hist)
        vwap       = calc_vwap(hist)
        fib        = calc_fibonacci(hist)
        stoch      = calc_stochastic(hist)
        mfi        = calc_mfi(hist)
        hma        = calc_hma(hist['Close'])
        delivery   = calc_delivery_proxy(hist)
        st         = calc_supertrend(hist)        # v5.0
        rs         = calc_relative_strength(hist) # v5.0
        wtrend     = calc_weekly_trend(hist)       # v5.0

        avg_to = (vp * lc) / 1e7
        if avg_to < CONFIG["MIN_LIQUIDITY_CR"]: return None

        # v5.0 quality gate: must not badly underperform NIFTY
        if rs < CONFIG["MIN_RELATIVE_STRENGTH"]: return None

        hma_trend = "UP" if lc > hma else "DOWN"

        return {
            "ticker": ticker,
            "symbol": ticker.replace(".NS",""), "name": ticker.replace(".NS",""),
            "sector": "Unknown",
            "price": lc, "pct_change": pct, "rsi": rsi,
            "sma_20": sma20, "price_vs_sma20": pvsma,
            "vol_surge": vs, "market_cap": 0,
            "macd_hist": macd["histogram"], "macd_cross": macd["crossover"],
            "bb_pct_b": bb["pct_b"], "bb_squeeze": bb["squeeze"], "bb_bandwidth": bb["bandwidth"],
            "adx": adx["adx"], "plus_di": adx["plus_di"], "minus_di": adx["minus_di"],
            "trend_strength": adx["trend_strength"],
            "obv": obv, "atr": atr["atr"], "atr_pct": atr["atr_pct"],
            "r1": sr["r1"], "r2": sr["r2"], "s1": sr["s1"], "s2": sr["s2"], "rr_sr": sr["rr"],
            "vwap": vwap["vwap"], "vwap_above": vwap["above"], "vwap_dist": vwap["dist_pct"],
            "fib_pos": fib["fib_pos"], "near_key_fib": fib["near_key"],
            "stoch_k": stoch["k"], "stoch_zone": stoch["zone"], "stoch_cross": stoch["cross"],
            "mfi": mfi["mfi"], "mfi_zone": mfi["zone"],
            "hma": hma, "hma_trend": hma_trend,
            "delivery_proxy": delivery, "sector_score": 0.5,
            # v5.0 additions
            "supertrend_dir": st["direction"], "supertrend_flip": st["flip"], "supertrend_val": st["value"],
            "relative_strength": rs, "weekly_trend": wtrend,
            # Placeholders
            "analyst_target": 'N/A', "analyst_rec": 'N/A',
            "inst_own": 0, "promoter_own": 0,
            "trailing_pe": 'N/A', "forward_pe": 'N/A', "price_to_book": 'N/A',
            "roe": 'N/A', "profit_margins": 'N/A', "debt_to_equity": 'N/A',
            "fifty_two_wk_high": 'N/A', "fifty_two_wk_low": 'N/A',
        }
    except:
        return None

# ═══════════════════════════════════════════════════════════════════════
#  PHASE 2: ENRICH — .info for top candidates only
# ═══════════════════════════════════════════════════════════════════════
def enrich_stock(stock_data):
    ticker = stock_data.get("ticker", f"{stock_data['symbol']}.NS")
    try:
        info = yf.Ticker(ticker).info
        stock_data["name"]            = info.get('shortName', stock_data['symbol'])
        stock_data["market_cap"]      = info.get('marketCap', 0)
        stock_data["sector"]          = info.get('sector', 'Unknown')
        stock_data["analyst_target"]  = info.get('targetMeanPrice', 'N/A')
        ar = info.get('recommendationKey', 'none').upper()
        stock_data["analyst_rec"]     = ar.replace("_", " ") if ar != 'NONE' else 'N/A'
        stock_data["inst_own"]        = info.get('heldPercentInstitutions', 0)
        stock_data["promoter_own"]    = info.get('heldPercentInsiders', 0)
        stock_data["trailing_pe"]     = info.get('trailingPE', 'N/A')
        stock_data["forward_pe"]      = info.get('forwardPE', 'N/A')
        stock_data["price_to_book"]   = info.get('priceToBook', 'N/A')
        stock_data["roe"]             = info.get('returnOnEquity', 'N/A')
        stock_data["profit_margins"]  = info.get('profitMargins', 'N/A')
        stock_data["debt_to_equity"]  = info.get('debtToEquity', 'N/A')
        stock_data["fifty_two_wk_high"] = info.get('fiftyTwoWeekHigh', 'N/A')
        stock_data["fifty_two_wk_low"]  = info.get('fiftyTwoWeekLow', 'N/A')
        stock_data["sector_score"]    = get_sector_score(stock_data["sector"])
        get_sector(ticker, info)
    except:
        pass
    return stock_data

# ═══════════════════════════════════════════════════════════════════════
#  BUILD MATRIX — 2-phase: fast scan ALL → enrich top 50
# ═══════════════════════════════════════════════════════════════════════
def build_matrix(tickers):
    console.print("[bold cyan]⚡ Phase 1: Fast scan (SuperTrend + RS filter)...[/bold cyan]")
    valid = []

    if RICH:
        with Progress(SpinnerColumn(), TextColumn("[progress.description]{task.description}"),
                      BarColumn(), TextColumn("{task.completed}/{task.total}"), console=console) as prog:
            task = prog.add_task("Scanning", total=len(tickers))
            with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
                futs = {ex.submit(fast_scan, t): t for t in tickers}
                for f in concurrent.futures.as_completed(futs):
                    r = f.result()
                    if r: valid.append(r)
                    prog.update(task, advance=1)
    else:
        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
            for r in ex.map(fast_scan, tickers):
                if r: valid.append(r)

    console.print(f"   📊 [bold]{len(valid)}[/bold] stocks passed Phase 1 (RS + liquidity filtered).")

    # Initial composite score
    for s in valid:
        sd = compute_composite(s)
        s['composite_score'] = sd['composite']
        s['sub_scores']      = sd['sub_scores']

    # Priority sort: VOLUME SURGE is the primary signal (nutana philosophy)
    # A 10x-volume stock should always beat a 1.1x-volume stock into the top-21
    def priority_key(x):
        vs = x.get('vol_surge', 1.0)
        # Volume tier multiplier — mirrors nutana_researcher's sort-by-vol approach
        if vs >= 10: vol_mult = 2.5
        elif vs >= 5: vol_mult = 2.0
        elif vs >= 3: vol_mult = 1.6
        elif vs >= 2: vol_mult = 1.3
        elif vs >= 1.5: vol_mult = 1.1
        else: vol_mult = 1.0
        base = x['composite_score'] * vol_mult
        if x.get('supertrend_dir') == 'UP':    base *= 1.1
        if x.get('supertrend_flip'):            base *= 1.15  # fresh breakout
        if x.get('weekly_trend') == 'BULLISH':  base *= 1.05
        if x.get('relative_strength', 0) > 2:   base *= 1.08  # strong RS bonus
        return base

    valid.sort(key=priority_key, reverse=True)

    # Enrich top 60 (buffer for cap/sector filter)
    top_60 = valid[:60]
    console.print(f"[bold cyan]⚡ Phase 2: Fetching fundamentals for top {len(top_60)}...[/bold cyan]")
    for i, s in enumerate(top_60):
        enrich_stock(s)
        if (i + 1) % 10 == 0:
            console.print(f"   📊 Enriched {i+1}/{len(top_60)}...")

    # Apply market-cap filter
    cap_limit = CONFIG["MAX_MARKET_CAP_CR"] * 1e7
    cf = [s for s in top_60 if s['market_cap'] == 0 or s['market_cap'] < cap_limit]

    # Re-score with fundamentals
    for s in cf:
        sd = compute_composite(s)
        s['composite_score'] = sd['composite']
        s['sub_scores']      = sd['sub_scores']
    cf.sort(key=lambda x: x['composite_score'], reverse=True)

    # Diversify and take exactly 21 + next_best pool
    TARGET    = CONFIG["TOP_CANDIDATES"]    # 21
    NB_TARGET = CONFIG["NEXT_BEST_POOL"]    # 10

    div = diversify(cf, max_per=3)
    top = div[:TARGET]
    if len(top) < TARGET:
        existing = {s['symbol'] for s in top}
        extras   = [s for s in cf if s['symbol'] not in existing]
        top.extend(extras[:TARGET - len(top)])

    # Next-best pool (stocks 22-31 for pyramid/reinvest scenarios)
    used = {s['symbol'] for s in top}
    next_best = [s for s in cf if s['symbol'] not in used][:NB_TARGET]

    console.print(f"[bold green]📊 Matrix: {len(top)} primary targets + {len(next_best)} next-best reserves.[/bold green]")
    return top, next_best

# ═══════════════════════════════════════════════════════════════════════
#  NEWS & BROKER INTELLIGENCE ENGINE  (v5.2)
#  Primary  : Economic Times, Moneycontrol, Business Standard, Livemint
#  Brokers  : Motilal Oswal Research360, HDFC Securities, ICICI Direct,
#             Kotak Securities, Sharekhan, Axis Direct, Angel One
#  Social   : Reddit, Twitter/X, ValuePickr, Traderji
#  Strategy : Google News RSS backbone + direct scrape fallbacks
#             All sources fetched in PARALLEL (3 threads per stock)
# ═══════════════════════════════════════════════════════════════════════
_NEWS_HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                   "AppleWebKit/537.36 (KHTML, like Gecko) "
                   "Chrome/121.0.0.0 Safari/537.36"),
    "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
    "Accept-Language": "en-IN,en-US;q=0.9,en;q=0.8",
    "DNT": "1", "Connection": "keep-alive",
}
_news_session = requests.Session()
_news_session.headers.update(_NEWS_HEADERS)


def _gnews(query: str, when: str = "3d", max_items: int = 6) -> list:
    """Google News RSS — reliable backbone. Returns list of headline strings."""
    items = []
    try:
        url  = (f"https://news.google.com/rss/search?q={urllib.parse.quote(query)}"
                f"+when:{when}&hl=en-IN&gl=IN&ceid=IN:en")
        r    = _news_session.get(url, timeout=10)
        feed = feedparser.parse(r.content)
        for e in feed.entries[:max_items]:
            src  = getattr(getattr(e, "source", None), "title", "") or ""
            date = e.get("published", "")[:16]
            headline = e.get("title", "").strip()
            if headline:
                items.append(f"[{src}] {headline}  ({date})")
    except Exception:
        pass
    return items


def _scrape_et(sym: str, cname: str) -> list:
    """
    Economic Times — primary source for Indian equity news.
    Tries the ET markets search page first; falls back to Google News
    targeted at ET so the result is always populated.
    """
    items = []
    # Attempt 1: direct ET markets search (light JSON endpoint)
    try:
        url = (f"https://economictimes.indiatimes.com/markets/stocks/news/"
               f"?symbol={sym.upper()}")
        r   = _news_session.get(url, timeout=8)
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
                    if self._in_head and len(t) > 30 and len(t) < 200:
                        self.texts.append(t)
            p = _TitleExtractor(); p.feed(r.text)
            items = [f"[Economic Times] {t}" for t in p.texts[:5]]
    except Exception:
        pass

    # Fallback: Google News targeted at ET (always works)
    if not items:
        items = _gnews(
            f'"{cname}" OR "{sym}" site:economictimes.indiatimes.com', "3d", 5
        )
    return items


def _scrape_moneycontrol(sym: str, cname: str) -> list:
    """
    Moneycontrol — India's #1 financial portal.
    Uses Google News targeted at MC (most reliable method).
    Also tries MC news search as primary with graceful fallback.
    """
    # Primary: targeted Google News on Moneycontrol
    items = _gnews(
        f'"{cname}" OR "{sym}" site:moneycontrol.com', "3d", 5
    )
    # Supplement with MC opinion / broker reports section
    if len(items) < 3:
        items += _gnews(
            f'"{cname}" OR "{sym}" (target OR upgrade OR downgrade) site:moneycontrol.com',
            "7d", 3
        )
    return items[:6]


def _scrape_broker_reports(sym: str, cname: str) -> list:
    """
    Multi-broker research reports — Motilal Oswal Research360, HDFC Securities,
    ICICI Direct, Kotak Securities, Sharekhan, Axis Direct, Angel One, SBI Sec.
    Uses Google News RSS (most reliable for paywalled research portals).
    Two passes: stock-specific + general broker coverage.
    """
    broker_sites = (
        "site:motilaloswal.com OR site:research360.in "
        "OR site:hdfcsec.com OR site:icicidirect.com "
        "OR site:kotaksecurities.com OR site:sharekhan.com "
        "OR site:axisdirect.in OR site:sbisec.co.in "
        "OR site:angelone.in"
    )
    # Pass 1 — buy/sell/target from dedicated broker sites
    q1 = (f'"{cname}" OR "{sym}" '
          f'("target" OR "buy" OR "accumulate" OR "outperform" OR "upgrade") '
          f'({broker_sites})')
    # Pass 2 — Moneycontrol broker desk (most comprehensive Indian broker coverage)
    q2 = (f'"{sym}" '
          f'("target price" OR "strong buy" OR "overweight" OR "downgrade" OR "hold") '
          f'site:moneycontrol.com')
    # Pass 3 — Business Standard broker wrap
    q3 = (f'"{cname}" OR "{sym}" '
          f'("analyst" OR "brokerage" OR "target" OR "rating") '
          f'site:business-standard.com')

    items  = _gnews(q1, "14d", 4)
    items += _gnews(q2, "14d", 3)
    items += _gnews(q3, "14d", 2)

    # Deduplicate keeping first occurrence (highest relevance)
    seen, out = set(), []
    for it in items:
        key = it[:60]
        if key not in seen:
            seen.add(key); out.append(it)
    return out[:7]


def fetch_all_intel(sd: dict) -> tuple:
    """
    Fetch (news, chatter, broker_reports) for a stock IN PARALLEL using 3 threads.
    Always returns a 3-tuple of non-empty strings (empty string if nothing found).

    Sources:
      news    → ET (primary) + Moneycontrol + Livemint + Business Standard
      chatter → Reddit, Twitter/X, ValuePickr, Traderji, StockTwits
      broker  → Motilal Oswal R360, HDFC Sec, ICICI Direct, Kotak, Sharekhan,
                Axis Direct, Angel One + Moneycontrol broker desk
    """
    sym   = sd["symbol"]
    # Clean company name for better query matching
    cname = (sd.get("name", sym)
               .split("Limited")[0].split("Ltd.")[0].split("Ltd")[0]
               .split("Private")[0].split("Pvt")[0].strip())
    cname = cname[:45]  # truncate very long names

    def _news() -> str:
        et    = _scrape_et(sym, cname)
        mc    = _scrape_moneycontrol(sym, cname)
        other = _gnews(
            f'"{cname}" OR "{sym}" '
            f'(site:livemint.com OR site:business-standard.com '
            f'OR site:financialexpress.com OR site:thehindu.com)',
            "3d", 3
        )
        combined = et + mc + other
        seen, out = set(), []
        for it in combined:
            k = it[:55]
            if k not in seen: seen.add(k); out.append(it)
        return "\n".join(out[:9])

    def _chatter() -> str:
        social = _gnews(
            f'"{cname}" OR "{sym}" '
            f'(site:reddit.com OR site:twitter.com OR site:x.com '
            f'OR site:stocktwits.com)',
            "2d", 4
        )
        forum  = _gnews(
            f'"{sym}" (site:valuepickr.com OR site:traderji.com OR site:screener.in)',
            "7d", 3
        )
        combined = social + forum
        seen, out = set(), []
        for it in combined:
            k = it[:55]
            if k not in seen: seen.add(k); out.append(it)
        return "\n".join(out[:6])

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


# Legacy wrappers — kept for any direct callers outside run_research_cycle
def fetch_news(sd):    return fetch_all_intel(sd)[0]
def fetch_chatter(sd): return fetch_all_intel(sd)[1]
def fetch_broker(sd):  return fetch_all_intel(sd)[2]

# ═══════════════════════════════════════════════════════════════════════
#  GEMINI AI — DEEP ANALYST v5.1 (3-tier: BUY / WATCH / SKIP)
#  T1/T2/T3/T4 targets, entry timing, catalysts, risk factors
# ═══════════════════════════════════════════════════════════════════════
def analyze_with_gemini(sd, news, chatter, broker, regime="RANGING"):
    ip         = float(sd['inst_own'])*100 if sd['inst_own'] else 0.0
    pp         = float(sd['promoter_own'])*100 if sd['promoter_own'] else 0.0
    price      = float(sd['price'])
    st_summary = f"{sd.get('supertrend_dir','?')}{'⚡FLIP' if sd.get('supertrend_flip') else ''}"

    # Signal truth table for prompt context
    sig_rsi  = "✅" if 30 <= sd['rsi'] <= 65 else "❌"
    # All comparisons use exact uppercase strings returned by the calc_* functions
    sig_macd = "✅" if sd['macd_cross'] == "BULLISH" else "❌"
    sig_vwap = "✅" if sd['vwap_above'] else "❌"
    sig_st   = "✅" if sd.get('supertrend_dir') == 'UP' else "❌"
    sig_stoch= "✅" if (sd['stoch_zone'] == 'OVERSOLD' and sd['stoch_cross'] == 'BULLISH') else ("⚠️" if sd['stoch_k'] < 50 else "❌")
    sig_fib  = "✅" if sd['near_key_fib'] else "❌"
    sig_hma  = "✅" if sd['hma_trend'] == 'UP' else "❌"
    sig_mfi  = "✅" if sd['mfi_zone'] == 'OVERSOLD' else ("⚠️" if sd['mfi'] > 50 else "❌")
    # Volume signal — most important single factor in nutana philosophy
    vs       = float(sd.get('vol_surge', 1.0))
    sig_vol  = "✅🔥" if vs >= 5.0 else ("✅" if vs >= 2.0 else ("⚠️" if vs >= 1.3 else "❌"))

    prompt = f"""You are an elite institutional intraday analyst for Indian equities (NSE).
Market Regime today: {regime}

═══ YOUR 3-TIER DECISION FRAMEWORK ═══

BUY  → Strong setup, act now. Requires: R:R ≥ 1.5, volume ≥ 1.3x, ≥ 3/9 signals bullish, clear catalyst.
WATCH → Good stock but entry timing off. Wait for: pullback to ideal entry, volume confirmation, or a specific trigger.
SKIP  → Weak setup, mixed signals, RSI>78 with no volume surge, or no catalyst at all. Do not trade.

CRITICAL RULES:
- Never approve R:R < 1.3 as BUY (hard floor)
- RSI > 78 = SKIP only if Vol < 2x (high RSI + volume surge = momentum continuation, not exhaustion)
- Vol < 1.1x on BUY with zero other signals = SKIP (no participation)
- A WATCH is NOT a failure — it keeps the best setups on radar for later entry
- Prefer WATCH over SKIP if the stock has 3+/9 signals and just needs better entry

⚡ VOLUME BREAKOUT OVERRIDE (highest priority rule):
- Vol ≥ 3x avg AND SuperTrend = UP → BUY immediately. Do NOT say WATCH for these.
- Vol ≥ 5x avg with any positive price action → BUY. Volume IS the signal.
- Vol ≥ 2x avg + MACD BULLISH → treat as strong confirmation, lean BUY not WATCH.
- Smart money moves first — big volume before news = accumulation. Trust the tape.

═══ STOCK DATA ═══
{sd['symbol']} ({sd.get('name','')}) | ₹{price:.2f} | {sd['pct_change']:+.2f}% today
🔊 VOLUME: {sd['vol_surge']:.2f}x avg ← PRIMARY SIGNAL (higher = stronger institutional conviction)
Sector: {sd.get('sector','N/A')} | Market Cap: ₹{sd['market_cap']/1e7:.0f}Cr
RS vs NIFTY: {sd.get('relative_strength',0):+.2f}% (5-day outperformance)
Weekly Trend: {sd.get('weekly_trend','?')} | SuperTrend: {st_summary}

═══ 9-SIGNAL DASHBOARD ═══
{sig_vol} VOLUME SURGE: {sd['vol_surge']:.2f}x avg ← MOST IMPORTANT (institutional footprint)
{sig_rsi} RSI: {sd['rsi']:.1f} (target: 30–65 sweet spot)
{sig_macd} MACD: {sd['macd_cross']} crossover | Histogram: {sd['macd_hist']:.4f}
{sig_vwap} VWAP: {"Above — buyers in control" if sd['vwap_above'] else "Below — sellers dominant"}
{sig_st} SuperTrend: {st_summary} | ADX: {sd['adx']:.1f} ({sd['trend_strength']})
{sig_stoch} Stochastic: %K={sd['stoch_k']:.0f} ({sd['stoch_zone']}) | Cross: {sd['stoch_cross']}
{sig_fib} Fibonacci: position={sd['fib_pos']:.2f} | Near key level: {sd['near_key_fib']}
{sig_hma} HMA: {sd['hma_trend']} | OBV: {sd['obv']}
{sig_mfi} MFI: {sd['mfi']:.0f} ({sd['mfi_zone']}) | BB Squeeze: {sd['bb_squeeze']}

ATR: {sd['atr']:.2f} ({sd['atr_pct']:.1f}%) | Delivery Proxy: {sd['delivery_proxy']:.2f}
Support S1: ₹{sd['s1']:.2f} | S2: ₹{sd.get('s2', sd['s1']*0.99):.2f}
Resist  R1: ₹{sd['r1']:.2f} | R2: ₹{sd.get('r2', sd['r1']*1.01):.2f}
52W High: ₹{sd.get('fifty_two_wk_high','N/A')} | 52W Low: ₹{sd.get('fifty_two_wk_low','N/A')}

═══ FUNDAMENTALS ═══
PE: {sd.get('trailing_pe','N/A')} | PB: {sd.get('price_to_book','N/A')} | ROE: {sd.get('roe','N/A')}
Margins: {sd.get('profit_margins','N/A')} | D/E: {sd.get('debt_to_equity','N/A')}
Institutional: {ip:.1f}% | Promoter: {pp:.1f}% | Sector score: {sd.get('sector_score',0.5):.2f}
Analyst consensus: {sd['analyst_rec']} | Analyst target: ₹{sd['analyst_target']}

═══ NEWS / CATALYST INTELLIGENCE ═══
NEWS:    {news[:400] if news else "No recent news found."}
CHATTER: {chatter[:300] if chatter else "No social chatter."}
BROKER:  {broker[:300] if broker else "No broker notes."}

═══ REQUIRED JSON OUTPUT ═══
Return ONLY this JSON structure (no markdown, no explanation):
{{
  "symbol": "{sd['symbol']}",
  "action": "BUY" or "WATCH" or "SKIP",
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
  "catalysts": ["catalyst 1", "catalyst 2"],
  "risk_factors": ["risk 1", "risk 2"],
  "watch_condition": "specific condition to enter if WATCH (leave empty string if BUY or SKIP)",
  "eod_prediction": price_as_number,
  "analysis": "2-3 sentence thesis explaining the trade setup and conviction"
}}

TARGETS GUIDANCE — STRICTLY INTRADAY (same day exit, hours not weeks):
⚠️  These are INTRADAY trades. Targets must be achievable TODAY. Do NOT use swing/multi-week targets.

MANDATORY TARGET FORMULA (use ATR={sd['atr']:.2f}, entry≈₹{price:.2f}):
- T1  = entry + 1.0×ATR = ₹{price + float(sd['atr']):.2f}  (25% exit here — first real profit lock)
- T2  = entry + 2.0×ATR = ₹{price + 2*float(sd['atr']):.2f}  (33% exit here)
- T3  = entry + 3.0×ATR = ₹{price + 3*float(sd['atr']):.2f}  (25% exit here — only if strong momentum)
- T4_trail = entry + 4.0×ATR = ₹{price + 4*float(sd['atr']):.2f}  (trail remainder)
- intraday_target = T3 price (your key daily target)
- stop_loss_price = entry − 1.5×ATR = ₹{price - 1.5*float(sd['atr']):.2f}  (hard stop, tighter than S1)
  Override: if S1 is CLOSER to entry than 1.5×ATR, use S1 instead
- ideal_entry = current price for immediate; S1 or VWAP for on_dip; R1 for on_breakout

These ATR-based targets ensure R:R ≥ 1.5 and are achievable within today's session.
NEVER set T1 more than 2×ATR away from entry for intraday. That is a swing target, not intraday.
- intraday_target = same as T3 (used for display)
Calculate REAL price numbers, not percentages."""

    for att in range(CONFIG["GEMINI_MAX_RETRIES"]):
        try:
            resp = client.models.generate_content(
                model='gemini-2.5-flash', contents=prompt,
                config=types.GenerateContentConfig(response_mime_type="application/json"))
            raw = resp.text.strip()
            if raw.startswith("```json"): raw = raw[7:-3].strip()
            elif raw.startswith("```"):   raw = raw[3:-3].strip()
            result = json.loads(raw)
            # Normalize: ensure intraday_target mirrors t3 if missing
            if "targets" in result:
                tgts = result["targets"]
                if not result.get("intraday_target"):
                    result["intraday_target"] = tgts.get("t3") or tgts.get("t2") or tgts.get("t1", price*1.02)
            return result
        except Exception as e:
            err = str(e)
            if "429" in err or "RESOURCE_EXHAUSTED" in err:
                console.print(f"   [yellow]⏳ Rate limit. Sleeping {CONFIG['GEMINI_RETRY_DELAY']}s ({att+1})...[/yellow]")
                time.sleep(CONFIG["GEMINI_RETRY_DELAY"])
            else:
                console.print(f"   [red]⚠️ Gemini error: {err}[/red]"); return None
    return None

# ═══════════════════════════════════════════════════════════════════════
#  HISTORY
# ═══════════════════════════════════════════════════════════════════════
def historical_accuracy():
    try:
        with open(TRADE_HISTORY_FILE) as f: h = json.load(f)
        if not h: return None
        w = sum(1 for t in h if t.get("outcome")=="WIN")
        l = sum(1 for t in h if t.get("outcome")=="LOSS")
        return {"wins": w, "losses": l, "rate": w/(w+l)*100 if (w+l)>0 else 0}
    except: return None

# ═══════════════════════════════════════════════════════════════════════
#  SANITISE numpy types for json.dump
# ═══════════════════════════════════════════════════════════════════════
def sanitize(obj):
    if isinstance(obj, dict):         return {k: sanitize(v) for k, v in obj.items()}
    if isinstance(obj, list):         return [sanitize(v) for v in obj]
    if isinstance(obj, np.bool_):     return bool(obj)
    if isinstance(obj, np.integer):   return int(obj)
    if isinstance(obj, np.floating):  return float(obj)
    if isinstance(obj, np.ndarray):   return obj.tolist()
    return obj

# ═══════════════════════════════════════════════════════════════════════
#  ELEGANT PER-STOCK DISPLAY — v5.1
# ═══════════════════════════════════════════════════════════════════════
# ═══════════════════════════════════════════════════════════════════════
#  AI SCORE — 0–10 composite rating for every stock
# ═══════════════════════════════════════════════════════════════════════
def compute_ai_score(s: dict, a: dict) -> float:
    """
    Weighted composite score 0–10, built from 5 dimensions:
      Signals   30 pts  (aligned/8 × 30)
      Confidence 25 pts  (Gemini confidence × 25)
      R:R        20 pts  (capped at R:R=4 → full marks)
      Volume     15 pts  (surge capped at 3× → full marks)
      Momentum   10 pts  (SuperTrend UP +4, flip +2, RS>0 +2, weekly bullish +2)
    Total 100 → divide by 10 → 0.0–10.0
    """
    sigs = int(a.get("signals_aligned", 0))
    conf = float(a.get("confidence_score", 0))
    rr   = float(a.get("risk_reward_ratio", 0))
    vol  = float(s.get("vol_surge", 1))

    pts_signals = (sigs / 8) * 30
    pts_conf    = conf * 25
    pts_rr      = min(rr / 4.0, 1.0) * 20
    pts_vol     = min(vol / 3.0, 1.0) * 15

    pts_mom = 0
    if s.get("supertrend_dir") == "UP":    pts_mom += 4
    if s.get("supertrend_flip"):           pts_mom += 2
    if s.get("relative_strength", 0) > 0: pts_mom += 2
    if s.get("weekly_trend") == "BULLISH": pts_mom += 2

    raw = pts_signals + pts_conf + pts_rr + pts_vol + pts_mom
    return round(min(raw / 10.0, 10.0), 1)


# ═══════════════════════════════════════════════════════════════════════
#  PER-STOCK DISPLAY — v5.2 (old-style flow, new info, clean lines)
#
#  Printed in two phases in run_research_cycle:
#    Phase A (before Gemini): header + news status  → _print_scan_header()
#    Phase B (after Gemini):  ➤ results + ACTION    → _display_stock_analysis()
# ═══════════════════════════════════════════════════════════════════════

LINE = "─" * 68

def _print_scan_header(s: dict, idx: int, total: int, has_news: bool):
    """Phase A — printed immediately, before waiting for Gemini."""
    price   = float(s["price"])
    pct     = float(s.get("pct_change", 0))
    vol     = float(s.get("vol_surge", 1))
    rs      = float(s.get("relative_strength", 0))
    st      = f"{s.get('supertrend_dir','?')}{'⚡' if s.get('supertrend_flip') else ''}"
    sigs_raw= s.get("composite_score", 0)  # pre-Gemini proxy
    sector  = s.get("sector", "")

    pct_col = "green" if pct >= 0 else "red"
    rs_col  = "green" if rs > 0   else "red"
    st_col  = "green" if s.get("supertrend_dir") == "UP" else "red"

    if RICH:
        console.print(f"\n{LINE}")
        console.print(
            f"[bold][{idx+1}/{total}] 🧠 Analyzing {s['symbol']} "
            f"(₹{price:.2f}) | [{pct_col}]{pct:+.2f}%[/{pct_col}]"
            f"  |  Vol: [cyan]{vol:.2f}x[/cyan]"
            f"  |  RS: [{rs_col}]{rs:+.2f}%[/{rs_col}]"
            f"  |  ST: [{st_col}]{st}[/{st_col}]"
            f"  |  Sector: {sector}[/bold]"
        )
        if has_news:
            console.print("   📰 [dim]News/Chatter/Broker Reports Acquired.[/dim]")
        else:
            console.print("   📭 [dim]No news found.[/dim]")
    else:
        print(f"\n{LINE}")
        print(f"[{idx+1}/{total}] Analyzing {s['symbol']} (₹{price:.2f}) | "
              f"Vol: {vol:.2f}x | RS: {rs:+.2f}% | ST: {st}")
        print(f"   {'📰 News/Chatter/Broker Reports Acquired.' if has_news else '📭 No news.'}")


def _display_stock_analysis(s: dict, a: dict, idx: int = 0, total: int = 0):
    """Phase B — printed after Gemini returns. Shows ➤ lines + ACTION verdict."""
    action    = a.get("action", "SKIP")
    sentiment = a.get("sentiment", "NEUTRAL")
    momentum  = a.get("momentum_status", "Unknown")
    conf      = float(a.get("confidence_score", 0))
    rr        = float(a.get("risk_reward_ratio", 0))
    sigs      = int(a.get("signals_aligned", 0))
    ai        = float(a.get("ai_score", compute_ai_score(s, a)))
    tgts      = a.get("targets", {})
    price     = float(s["price"])
    sl        = float(a.get("stop_loss_price", s.get("s1", price * 0.985)))
    t1        = float(tgts.get("t1", price * 1.01))
    t2        = float(tgts.get("t2", price * 1.02))
    t3        = float(tgts.get("t3", price * 1.035))
    cats      = a.get("catalysts", [])
    risks     = a.get("risk_factors", [])
    watch_c   = a.get("watch_condition", "")
    thesis    = a.get("analysis", "")
    entry_d   = a.get("entry", {})
    e_timing  = entry_d.get("timing", "immediate")
    e_price   = float(entry_d.get("ideal_entry", price))

    bar    = "█" * int(conf * 10) + "░" * (10 - int(conf * 10))
    ai_col = "green" if ai >= 7 else "yellow" if ai >= 5 else "red"
    sent_icon = {"BULLISH": "🟢", "BEARISH": "🔴", "NEUTRAL": "🟡"}.get(sentiment, "⚪")

    if not RICH:
        print(f"  ➤ Sentiment: {sentiment} | Momentum: {momentum}")
        print(f"  ➤ AI Score: {ai:.1f}/10 {bar}  |  Confidence: {conf*100:.0f}%  |  R:R: {rr:.1f}  |  Sigs: {sigs}/8")
        if action == "BUY":
            print(f"  ➤ Entry: ₹{e_price:.2f} ({e_timing})  |  SL: ₹{sl:.2f}  |  T1: ₹{t1:.2f}  T2: ₹{t2:.2f}  T3: ₹{t3:.2f}")
            if cats:  print(f"  ➤ Catalyst: {cats[0][:100]}")
            if thesis: print(f"  ➤ Thesis: {thesis[:110]}")
            print("  🔥 ACTION: BUY APPROVED")
        elif action == "WATCH":
            cond = watch_c or (cats[0] if cats else thesis[:90] if thesis else "Needs better entry")
            print(f"  ➤ Wait for: {cond[:110]}")
            if thesis: print(f"  ➤ Thesis: {thesis[:110]}")
            print("  👁  ACTION: WATCH")
        else:
            reason = thesis[:110] if thesis else a.get("indicator_confluence","")[:80]
            print(f"  🧊 ACTION: SKIP — {reason}")
        return

    # ── RICH ────────────────────────────────────────────────────────
    console.print(
        f"  ➤ Sentiment: {sent_icon} [bold]{sentiment}[/bold]"
        f"  |  Momentum: {momentum}"
        f"  |  Sigs: [bold]{sigs}/8[/bold]"
        f"  |  Vol: [cyan]{float(s.get('vol_surge',1)):.2f}x[/cyan]"
    )
    console.print(
        f"  ➤ AI Score: [bold {ai_col}]{ai:.1f}/10[/bold {ai_col}] [{ai_col}]{bar}[/{ai_col}]"
        f"  |  Confidence: [bold]{conf*100:.0f}%[/bold]"
        f"  |  R:R: [bold]{rr:.1f}[/bold]"
        f"  |  Target: ₹{t3:.2f}"
    )

    if action == "BUY":
        console.print(
            f"  ➤ Entry: [cyan]₹{e_price:.2f}[/cyan] ({e_timing})"
            f"  |  SL: [red]₹{sl:.2f}[/red]"
            f"  |  T1: [green]₹{t1:.2f}[/green]"
            f"  |  T2: [green]₹{t2:.2f}[/green]"
            f"  |  T3: [bold green]₹{t3:.2f}[/bold green]"
        )
        if cats:
            console.print(f"  ➤ Catalyst: [dim]{cats[0][:110]}[/dim]")
        if thesis:
            console.print(f"  ➤ Thesis: [dim]{thesis[:130]}[/dim]")
        console.print(f"  [bold green]🔥 ACTION: BUY APPROVED[/bold green]")

    elif action == "WATCH":
        cond = watch_c or (cats[0] if cats else thesis[:90] if thesis else "Needs better entry")
        console.print(f"  ➤ Wait for: [yellow]{cond[:120]}[/yellow]")
        if thesis:
            console.print(f"  ➤ Thesis: [dim]{thesis[:130]}[/dim]")
        console.print(f"  [bold yellow]👁  ACTION: WATCH[/bold yellow]")

    else:
        # SKIP — one clear line
        reason = thesis[:110] if thesis else a.get("indicator_confluence","")[:80]
        console.print(f"  [dim]🧊 ACTION: SKIP — {reason}[/dim]")


# ═══════════════════════════════════════════════════════════════════════
#  SINGLE RESEARCH CYCLE — v5.1 (saves ALL stocks, 3-tier: BUY/WATCH/SKIP)
# ═══════════════════════════════════════════════════════════════════════
def run_research_cycle(regime, meta):
    """One full research pass. Returns (buy_list, watch_list, next_best_pool, all_stocks)."""
    tickers = fetch_nifty500()
    if not tickers:
        console.print("[yellow]⚠️ No tickers. Sitting out.[/yellow]")
        return [], [], [], []

    top, next_best = build_matrix(tickers)
    if not top:
        console.print("[yellow]⚠️ No targets after matrix. Sitting out.[/yellow]")
        return [], [], [], []

    corr_warnings = check_correlations([c['symbol'] for c in top])
    for s1_sym, s2_sym, cv in corr_warnings:
        console.print(f"[yellow]⚠️ Corr: {s1_sym}↔{s2_sym} (r={cv:.2f})[/yellow]")

    TOTAL      = len(top)
    master     = []   # BUY
    watch_list = []   # WATCH
    all_stocks = []   # ALL 21

    console.print(f"\n[bold cyan]{'═'*70}[/bold cyan]")
    console.print(f"[bold cyan]  🔬 DEEP ANALYSIS — {TOTAL} STOCKS  │  3-tier: BUY / WATCH / SKIP[/bold cyan]")
    console.print(f"[bold cyan]{'═'*70}[/bold cyan]")

    for i, s in enumerate(top):
        if i > 0 and i % CONFIG["GEMINI_BATCH_SIZE"] == 0:
            console.print(f"\n   [dim]⏳ Batch pause {CONFIG['GEMINI_BATCH_DELAY']}s...[/dim]")
            time.sleep(CONFIG["GEMINI_BATCH_DELAY"])

        # ── Phase A: fetch news/chatter/broker IN PARALLEL, then print header ──
        news, chatter, broker = fetch_all_intel(s)   # 3 threads, ~same time as 1
        has_news = bool(news or chatter or broker)
        _print_scan_header(s, i, TOTAL, has_news)     # user sees this BEFORE Gemini waits

        # ── Phase A → B bridge: call Gemini (slow ~15-30 s) ──────────────
        a = analyze_with_gemini(s, news, chatter, broker, regime)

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
                    "t1": s['r1'], "t2": s['r1']*1.01,
                    "t3": s['r1']*1.02, "t4_trail": s['r1']*1.03
                },
                "stop_loss_price": s['s1'],
                "intraday_target": s['r1'],
                "watch_condition": "", "eod_prediction": s['price'],
            }

        # Merge all technicals into the AI record
        for k in ['vol_surge','price','atr','atr_pct','sector','s1','s2','r1','r2',
                  'bb_squeeze','adx','obv','hma_trend','fib_pos','stoch_zone','stoch_k',
                  'stoch_cross','mfi','mfi_zone','vwap_above','near_key_fib','rsi',
                  'macd_cross','macd_hist','sector_score','delivery_proxy',
                  'composite_score','sub_scores','supertrend_dir','supertrend_flip',
                  'relative_strength','weekly_trend','name','pct_change',
                  'market_cap','analyst_rec','analyst_target','trend_strength']:
            if k in s:
                a[k] = s[k]
        a['current_price'] = s['price']
        a['corr_warnings'] = [
            f"{x}↔{y}(r={z:.2f})"
            for x, y, z in corr_warnings if s['symbol'] in (x, y)
        ]

        # Compute AI Score and final_rank
        a['ai_score']   = compute_ai_score(s, a)
        rr              = float(a.get('risk_reward_ratio', 1))
        conf            = float(a.get('confidence_score', 0))
        a['final_rank'] = conf * min(rr / 3.0, 1.0) * float(s.get('composite_score', 0.5))

        # Display compact per-stock block
        _display_stock_analysis(s, a, i, TOTAL)

        action = a.get("action", "SKIP")
        all_stocks.append(a)

        if action == "BUY":
            master.append(a)
        elif action == "WATCH":
            watch_list.append(a)

        time.sleep(3)

    # Sort lists by conviction
    master.sort(key=lambda x: x.get('final_rank', 0), reverse=True)
    watch_list.sort(key=lambda x: x.get('confidence_score', 0), reverse=True)

    return sanitize(master), sanitize(watch_list), sanitize(next_best), sanitize(all_stocks)

# ═══════════════════════════════════════════════════════════════════════
#  MAIN — supports --loop mode for agentic continuous scanning
# ═══════════════════════════════════════════════════════════════════════
def is_market_hours():
    """True if current IST time is within market hours (9:15–15:30)."""
    try:
        from datetime import timezone
        ist = datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)
        if ist.weekday() >= 5: return False  # weekend
        start = ist.replace(hour=9, minute=15, second=0, microsecond=0)
        end   = ist.replace(hour=15, minute=30, second=0, microsecond=0)
        return start <= ist <= end
    except: return True

def print_mission_control(master, watch_list=None):
    """Final summary table — clean, ranked, AI Score prominent."""
    buy_n   = len(master)
    watch_n = len(watch_list) if watch_list else 0

    if RICH:
        console.print()
        if master:
            t = Table(
                title=f"🔥  {buy_n} BUY  │  👁 {watch_n} WATCH  —  MISSION CONTROL",
                box=box.SIMPLE_HEAD, title_style="bold cyan",
                show_lines=False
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
                ai_col  = "green" if ai >= 7 else "yellow" if ai >= 5 else "red"
                rs_col  = "green" if rs > 0 else "red"
                rr_col  = "green" if rr >= 2.5 else "yellow" if rr >= 2 else "red"
                t.add_row(
                    str(i+1),
                    it.get("symbol","?"),
                    f"[bold {ai_col}]{ai:.1f}[/bold {ai_col}]",
                    f"{conf*100:.0f}%",
                    f"[{rr_col}]{rr:.1f}[/{rr_col}]",
                    str(it.get("signals_aligned","?")),
                    f"{it.get('vol_surge',0):.1f}x",
                    f"₹{sl}",
                    f"₹{tgts.get('t1','?')}",
                    f"₹{tgts.get('t2','?')}",
                    f"₹{tgts.get('t3','?')}",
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
            wt.add_column("#",        width=3,  style="bold", justify="right")
            wt.add_column("Symbol",   width=10, style="bold yellow")
            wt.add_column("AI",       width=6,  justify="right")
            wt.add_column("Conf%",    width=6,  justify="right")
            wt.add_column("R:R",      width=5,  justify="right")
            wt.add_column("Sigs",     width=5,  justify="right")
            wt.add_column("Entry@",   width=9,  justify="right")
            wt.add_column("Condition", width=42)
            for i, it in enumerate(watch_list):
                ai   = float(it.get("ai_score", 0))
                conf = float(it.get("confidence_score", 0))
                rr   = float(it.get("risk_reward_ratio", 0))
                ep   = float(it.get("entry", {}).get("ideal_entry", it.get("current_price", 0)))
                ai_col = "yellow" if ai >= 5 else "red"
                wt.add_row(
                    str(i+1),
                    it.get("symbol","?"),
                    f"[{ai_col}]{ai:.1f}[/{ai_col}]",
                    f"{conf*100:.0f}%",
                    f"{rr:.1f}",
                    str(it.get("signals_aligned","?")),
                    f"₹{ep:.2f}",
                    (it.get("watch_condition","") or "")[:42],
                )
            console.print(wt)

    else:
        SEP = "═" * 78
        print(f"\n{SEP}")
        print(f"  {'#':<3}  {'Symbol':<12}  {'AI':>5}  {'Conf':>5}  "
              f"{'R:R':>4}  {'Sigs':>4}  {'SL':>9}  {'T1':>9}  {'T2':>9}  {'T3':>9}")
        print("─" * 78)
        for i, it in enumerate(master):
            tgts = it.get("targets", {})
            print(f"  {i+1:<3}  {it.get('symbol',''):<12}  "
                  f"{it.get('ai_score',0):>4.1f}  "
                  f"{it.get('confidence_score',0)*100:>4.0f}%  "
                  f"{it.get('risk_reward_ratio',0):>4.1f}  "
                  f"{it.get('signals_aligned',0):>4}/8  "
                  f"₹{str(it.get('stop_loss_price','?')):>8}  "
                  f"₹{str(tgts.get('t1','?')):>8}  "
                  f"₹{str(tgts.get('t2','?')):>8}  "
                  f"₹{str(tgts.get('t3','?')):>8}")
        if watch_list:
            print(f"\n  WATCH ({watch_n}):  " +
                  "  ".join(f"{it.get('symbol','')}"
                             f"(AI {it.get('ai_score',0):.1f})" for it in watch_list))
        print(SEP)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="NEXUS ALPHA RESEARCHER v5.2")
    parser.add_argument("--loop", type=int, default=0,
                        help="Run continuously every N minutes during market hours (0=single run)")
    args = parser.parse_args()

    if RICH:
        console.print(Panel.fit(
            "[bold cyan]NEXUS ALPHA RESEARCHER v5.2[/bold cyan]\n"
            "[dim]14 Indicators | SuperTrend | Relative Strength | Multi-TF[/dim]\n"
            "[dim]3-Tier AI: BUY / WATCH / SKIP | T1/T2/T3 Targets | Catalysts[/dim]\n"
            "[dim]ET + Moneycontrol + Motilal R360 + HDFC/ICICI/Kotak/Sharekhan[/dim]\n"
            "[dim]ALL 21 Stocks Saved | Parallel News | Agentic Loop | next_best Pool[/dim]",
            border_style="cyan", padding=(1, 4)))
    else:
        print("🟢 NEXUS ALPHA RESEARCHER v5.2")

    if not load_learned_weights():
        console.print("[dim]Using default weights.[/dim]")
    analyze_and_learn()

    acc = historical_accuracy()
    if acc:
        console.print(f"📈 History: [green]{acc['wins']}W[/green] / [red]{acc['losses']}L[/red] | Rate: {acc['rate']:.1f}%")

    # Fetch NIFTY once for relative-strength calculations
    fetch_nifty_history()

    cycle = 0
    while True:
        cycle += 1
        start = time.time()
        console.print(f"\n[bold cyan]━━━ SCAN CYCLE #{cycle} ━━━[/bold cyan]")

        regime, meta = detect_market_regime()
        if regime == "TRENDING_DOWN":
            console.print("[yellow]⚠️ Downtrend detected. Focusing on RS leaders & volume breakouts.[/yellow]")
            # In a downtrend, don't raise composite score threshold (blocks volume breakouts)
            # Instead tighten RS: stock must at least match NIFTY (no laggards)
            CONFIG["MIN_RELATIVE_STRENGTH"] = max(CONFIG["MIN_RELATIVE_STRENGTH"], 0.0)

        compute_sector_momentum()

        master, watch_list, next_best, all_stocks = run_research_cycle(regime, meta)

        # Save COMPLETE report — all 21 analysed stocks preserved
        report = {
            "generated_at": datetime.now().isoformat(),
            "cycle":        cycle,
            "regime":       regime,
            "market_meta":  meta,
            "summary": {
                "total_analysed": len(all_stocks),
                "buy_count":      len(master),
                "watch_count":    len(watch_list),
                "skip_count":     len(all_stocks) - len(master) - len(watch_list),
            },
            "candidates":     master,       # BUY (executor trades these)
            "watch_list":     watch_list,    # WATCH (executor monitors these)
            "next_best_pool": next_best,     # reserves for pyramid / reinvest
            "all_stocks":     all_stocks,    # every analysed stock (GUI + logging)
        }
        with open(REPORT_FILE, "w") as f:
            json.dump(report, f, indent=4)

        elapsed = time.time() - start
        buy_n   = len(master)
        watch_n = len(watch_list)
        console.print(
            f"\n[bold green]🎯 Cycle #{cycle} done.  "
            f"BUY: {buy_n}  WATCH: {watch_n}  "
            f"→ {REPORT_FILE}[/bold green]"
        )
        console.print(f"⏱️ Time: {elapsed:.0f}s")

        print_mission_control(master, watch_list)

        if master:
            send_notification(
                f"NEXUS: {buy_n} BUY + {watch_n} WATCH (Cycle {cycle})",
                f"Top: {master[0]['symbol']} RR={master[0].get('risk_reward_ratio','?')}"
            )
        else:
            send_notification(
                f"NEXUS: 0 BUY, {watch_n} WATCH (Cycle {cycle})",
                "No high-conviction setups right now."
            )

        if args.loop <= 0:
            break  # single run

        if not is_market_hours():
            console.print("[yellow]Market closed. Stopping loop.[/yellow]")
            break

        console.print(f"\n[dim]⏰ Next scan in {args.loop} minutes. Ctrl+C to stop.[/dim]")
        try:
            time.sleep(args.loop * 60)
        except KeyboardInterrupt:
            console.print("\n[yellow]⏹️ Loop stopped by user.[/yellow]")
            break
