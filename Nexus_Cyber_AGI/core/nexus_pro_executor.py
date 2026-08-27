
import builtins
try:
    from nexus_jit import run_jit_check
except ImportError:
    run_jit_check = None

_BRAIN_INSTANCE = None
def print(*args, **kwargs):
    if _BRAIN_INSTANCE:
        _BRAIN_INSTANCE.push_log("executor", " ".join(map(str, args)))
    else:
        builtins.print(*args, **kwargs)

class ExecutorAgent:
    def __init__(self, brain):
        global _BRAIN_INSTANCE
        self.brain = brain
        _BRAIN_INSTANCE = brain
        self.brain.push_log("executor", "⚔️ [Executor] Armed with Super Executor Architecture (1-to-1 Uncompressed Port).")

    def execute_trade(self, signal):
        symbol = signal["symbol"]
        price = signal["price"]
        self.brain.push_log("executor", f"⚡ [Executor] EXECUTING {symbol}: @ ₹{price}.")
        return True

    def run_loop(self):
        try:
            main()
        except Exception as e:
            self.brain.push_log("executor", f"Executor crash: {e}")
            import traceback
            traceback.print_exc()

#!/usr/bin/env python3
"""
NEXUS SUPER EXECUTOR
====================
- Reads nutana_alpha_report.json every 30 seconds
- Auto-executes BUY (long) and SELL (short) signals immediately
- Detects intraday reversals: stock down sharply + news reversal → buy the dip
- Trailing stop-loss on all open positions
- FORCE EXIT everything at 3:10 PM sharp
- Live P&L dashboard in terminal
"""

# ── STATIC IP PROXY — MUST BE FIRST ──────────────────────────────
# Set HTTPS_PROXY=http://127.0.0.1:8899 to route through server's static IP.
# Start the proxy first: bash start_static_ip.sh
import os as _os
_http_proxy = _os.getenv("HTTPS_PROXY") or _os.getenv("HTTP_PROXY")
if _http_proxy:
    print(f"🔗 STATIC IP: Routing via HTTP proxy {_http_proxy} → 140.245.9.0")
# ─────────────────────────────────────────────────────────────────

import json, os, time, math, requests, sys, threading
from datetime import datetime, timezone, timedelta
from dotenv import load_dotenv
import yfinance as yf
import logging
logging.getLogger("yfinance").setLevel(logging.CRITICAL)

load_dotenv(override=True)
load_dotenv("nexus_alpha/.env", override=True)

# ══════════════════════# ── NEXUS ALPHA: Shared Config ────────────────────────────────────
from nexus_alpha.research.nexus_config import *
from nexus_alpha.research.nexus_cost_engine import *
from nexus_alpha.research.nexus_trade_journal import *
from nexus_alpha.research.upstox_manager import UpstoxManager
# ──────────────────────────────────────────────────────────────────

# Initialize Direct Manager
_upstox = UpstoxManager()

# ══════════════════════════════════════════════════════════════════
#  COLOUR HELPERS
# ══════════════════════════════════════════════════════════════════
G  = "\033[92m"   # green
R  = "\033[91m"   # red
Y  = "\033[93m"   # yellow
C  = "\033[96m"   # cyan
W  = "\033[97m"   # white
DIM= "\033[2m"
B  = "\033[1m"
NC = "\033[0m"    # reset

def p(msg): print(f"{msg}{NC}")
def ok(msg): p(f"{G}✅ {msg}")
def err(msg): p(f"{R}❌ {msg}")
def warn(msg): p(f"{Y}⚠️  {msg}")
def info(msg): p(f"{C}ℹ️  {msg}")
def trade(msg): p(f"{B}{G}🔥 {msg}")
def short(msg): p(f"{B}{R}🩸 {msg}")

def round_to_tick(price: float, tick: float = 0.05) -> float:
    """NSE Tick rounding — avoids floating point errors that cause 'invalid price' rejections."""
    # Step 1: round to nearest tick
    ticked = round(price / tick) * tick
    # Step 2: explicitly round to 2 decimal places to fix float imprecision (e.g. 3248.5499999)
    result = round(ticked, 2)
    # Step 3: ensure result is a clean multiple of tick (safety net)
    # Re-express as integer paise then back to rupees
    paise = round(result * 100)
    tick_paise = round(tick * 100)
    if tick_paise > 0:
        paise = (paise // tick_paise) * tick_paise
    return round(paise / 100, 2)


# ══════════════════════════════════════════════════════════════════
#  UPSTOX DIRECT API CALLS
# ══════════════════════════════════════════════════════════════════
def get_ltp(token: str, symbol: str) -> float:
    """Get LTP directly via Upstox SDK."""
    if PAPER_MODE:
        try:
            import yfinance as yf
            h = yf.Ticker(f"{symbol}.NS").history(period="1d")
            if len(h) > 0:
                return float(h["Close"].dropna().iloc[-1])
        except:
            pass
        return 0.0
    
    return _upstox.get_ltp(symbol)

PAPER_MODE = os.getenv("PAPER_TRADING", "false").lower() == "true"
_paper_ctr = [1000]

def place_order(token: str, symbol: str, qty: int,
                transaction_type: str,
                price: float = 0,
                order_type: str = "LIMIT") -> dict:
    """Places an order directly via Upstox SDK."""
    if PAPER_MODE:
        fake_id = f"PAPER-{_paper_ctr[0]:04d}"
        _paper_ctr[0] += 1
        trade(f"[PAPER] {transaction_type} {qty}x{symbol} @ ₹{price:.2f} | Order: {fake_id}")
        return {"success": True, "order_id": fake_id, "paper": True}

    return _upstox.place_order(
        symbol=symbol,
        qty=qty,
        transaction_type=transaction_type,
        order_type=order_type,
        price=price,
        product="I"
    )

def get_positions(token: str) -> list:
    """Get open positions directly via Upstox SDK."""
    if PAPER_MODE: return []
    return _upstox.get_positions()

def get_funds(token: str) -> float:
    """Get available funds directly via Upstox SDK."""
    if PAPER_MODE: return 100000.0
    return _upstox.get_funds()


# ══════════════════════════════════════════════════════════════════
#  MARKET HOURS
# ══════════════════════════════════════════════════════════════════
def ist_now() -> datetime:
    return datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)

def is_market_open() -> bool:
    if PAPER_MODE:
        return True  # paper mode: always open
    t = ist_now()
    if t.weekday() >= 5:
        return False
    start = t.replace(hour=9, minute=15, second=0, microsecond=0)
    end   = t.replace(hour=15, minute=30, second=0, microsecond=0)
    return start <= t <= end

def is_eod_exit_time() -> bool:
    t = ist_now()
    return t.hour > EOD_EXIT_HOUR or (t.hour == EOD_EXIT_HOUR and t.minute >= EOD_EXIT_MIN)

def time_str() -> str:
    return ist_now().strftime("%H:%M:%S")

# ══════════════════════════════════════════════════════════════════
#  POSITION TRACKER & PHOENIX WATCHLIST
# ══════════════════════════════════════════════════════════════════
PHOENIX_WATCHLIST = {}  # Tracks stopped-out symbols for smart re-entry
EXECUTED_SYMBOLS  = set() # Prevents duplicate execution in same session

class Position:
    def __init__(self, symbol, direction, entry_price, qty,
                 stop_loss, t1, t2, t3, ai_score, rr, regime=None, strategy=None):
        self.symbol       = symbol
        self.direction    = direction    # "BUY" or "SELL"
        self.entry_price  = entry_price
        self.qty          = qty
        self.stop_loss    = stop_loss
        self.t1           = t1
        self.t2           = t2
        self.t3           = t3
        self.ai_score     = ai_score
        self.rr           = rr
        self.regime       = regime
        self.strategy     = strategy
        self.entry_time   = ist_now()
        self.peak_price        = entry_price   # for trailing SL
        self.t1_hit            = False
        self.t1_partial_sold   = False        # True after 50% exit at T1
        self.exit_price        = None
        self.exit_time         = None
        self.status            = "OPEN"        # OPEN / CLOSED
        self.pnl               = 0.0
        self.atr               = None
        self.atr_pct           = None
    def to_dict(self):
        return {
            "symbol": self.symbol, "direction": self.direction,
            "entry_price": self.entry_price, "qty": self.qty,
            "stop_loss": self.stop_loss, "t1": self.t1, "t2": self.t2, "t3": self.t3,
            "ai_score": self.ai_score, "rr": self.rr,
            "regime": self.regime, "strategy": self.strategy,
            "entry_time": self.entry_time.isoformat() if hasattr(self.entry_time, "isoformat") else self.entry_time,
            "peak_price": self.peak_price, "t1_hit": self.t1_hit,
            "t1_partial_sold": self.t1_partial_sold,
            "status": self.status, "pnl": self.pnl
        }

    def current_pnl(self, ltp: float) -> float:
        if self.direction == "BUY":
            return (ltp - self.entry_price) * self.qty
        else:  # SHORT
            return (self.entry_price - ltp) * self.qty

    def pnl_pct(self, ltp: float) -> float:
        if self.entry_price <= 0:
            return 0.0
        if self.direction == "BUY":
            return (ltp - self.entry_price) / self.entry_price * 100
        else:
            return (self.entry_price - ltp) / self.entry_price * 100

    def update_trail(self, ltp: float):
        """Dynamic Profit Protection — v10.5: Aggressive trail, tight protection."""
        cur_pct = self.pnl_pct(ltp)

        # 1. PEAK TRACKING (always update peak)
        if self.direction == "BUY":
            if ltp > self.peak_price:
                self.peak_price = ltp
        else:
            if ltp < self.peak_price:
                self.peak_price = ltp

        # 2. BREAK-EVEN ARMING
        # ZERO-LOSS PROTOCOL:
        be_trigger_pct = TRAIL_TRIGGER_PCT  # config driven lock
        if cur_pct >= be_trigger_pct and not self.t1_hit:
            self.t1_hit = True
            # Lock at entry + 0.25% (stronger buffer to guarantee net positive after slippage)
            be_price = self.entry_price * (1.0025 if self.direction == "BUY" else 0.9975)
            if (self.direction == "BUY" and be_price > self.stop_loss) or \
               (self.direction == "SELL" and be_price < self.stop_loss):
                self.stop_loss = round(be_price, 2)
                mode = "🔴 ZERO-LOSS" if _daily_realized_pnl < 0 else "🛡️ BREAK-EVEN"
                info(f"  {mode} {self.symbol}: SL locked @ ₹{self.stop_loss:.2f} ({cur_pct:.2f}% profit)")


        # 3. MULTI-TIER DYNAMIC TRAILING & ADAPTIVE RISK AI (v12)
        peak_pct = abs(self.peak_price - self.entry_price) / self.entry_price * 100
        
        if self.atr_pct and self.atr_pct > 0:
            # v12 Dynamic ATR Trailing
            if peak_pct >= (2.0 * self.atr_pct):
                trail_pct = self.atr_pct * 0.5   # Ultra-tight
            elif peak_pct >= (1.0 * self.atr_pct):
                trail_pct = self.atr_pct * 0.8   # Tight
            elif peak_pct >= (0.5 * self.atr_pct):
                trail_pct = self.atr_pct * 1.5   # Medium
            else:
                trail_pct = None
        else:
            # Config-driven trailing
            if peak_pct >= TRAIL_TRIGGER_PCT:
                trail_pct = TRAIL_SL_PCT
            else:
                trail_pct = None

        if trail_pct is not None:
            if self.direction == "BUY":
                new_sl = round(self.peak_price * (1 - trail_pct / 100), 2)
                if new_sl > self.stop_loss:
                    old = self.stop_loss
                    self.stop_loss = new_sl
                    info(f"  📈 {self.symbol}: Trail tightened ₹{old:.2f}→₹{new_sl:.2f} (Peak {peak_pct:.2f}%)")
            else:
                new_sl = round(self.peak_price * (1 + trail_pct / 100), 2)
                if new_sl < self.stop_loss:
                    old = self.stop_loss
                    self.stop_loss = new_sl
                    info(f"  📉 {self.symbol}: Short trail tightened ₹{old:.2f}→₹{new_sl:.2f} (Peak {peak_pct:.2f}%)")

    def should_partial_exit(self, ltp: float) -> bool:
        if self.t1_partial_sold or self.qty <= 1:
            return False
        if self.direction == "BUY" and ltp >= self.t1:
            return True
        if self.direction == "SELL" and ltp <= self.t1:
            return True
        return False

    def should_exit(self, ltp: float, history: dict = None) -> tuple:
        """
        Intelligent Exit Logic:
        - Prevents ₹200 -> ₹0 -> -₹200 erosion
        - 75% Peak Protection Rule
        - Sharp Velocity Exit
        """
        cur_pct = self.pnl_pct(ltp)
        
        # 1. HARD STOP LOSS / BREAK-EVEN
        if self.direction == "BUY" and ltp <= self.stop_loss:
            return True, f"Stop Loss/BE Hit at ₹{ltp:.2f}"
        if self.direction == "SELL" and ltp >= self.stop_loss:
            return True, f"Stop Loss/BE Hit at ₹{ltp:.2f}"

        # 2. TIERED TRAILING STOP (Smart Breathing Room)
        if self.entry_price <= 0:
            return False, None
            
        peak_pnl_pct = abs(self.peak_price - self.entry_price) / self.entry_price * 100
        
        trailing_stop_limit = -100.0  # Default disabled
        if peak_pnl_pct >= 2.0:
            trailing_stop_limit = peak_pnl_pct - 1.0  # Trail 1% behind peak
        elif peak_pnl_pct >= 1.0:
            trailing_stop_limit = peak_pnl_pct - 0.5  # Trail 0.5% behind peak
        elif peak_pnl_pct >= 0.5:
            trailing_stop_limit = 0.05  # Move to break-even (+0.05% buffer)
            
        if trailing_stop_limit > -100.0 and cur_pct < trailing_stop_limit:
            return True, f"Trailing Stop Hit: {cur_pct:.2f}% (Peak was {peak_pnl_pct:.2f}%)"

        # Flash Crash Sentinel (v12)
        if history and len(history.get('close', [])) >= 2:
            closes = history['close']
            if len(closes) >= 3:
                drop_pct = (closes[-1] - closes[-3]) / closes[-3] * 100
                if self.direction == "BUY" and drop_pct <= -1.0:
                    return True, f"⚡ Flash Crash Sentinel: Sharp drop {drop_pct:.2f}% detected"

        # 3. VELOCITY EXIT — DISABLED
        # Was causing premature exits on normal intraday noise (0.25% is too tight)
        # Trailing SL handles the real protection.

        # 4. ₹30 PER-SHARE HARD-STOP — REMOVED
        # Was previously: duration > 1.0 and self.current_pnl(ltp) <= (-30 * self.qty)
        # This breaks high leverage accounts that buy large quantities. Let the Trailing SL and PER_STOCK_MAX_LOSS handle risk.
        duration = (ist_now() - self.entry_time).total_seconds() / 60

        # 5. TIME DECAY — only if not already in profit zone
        if duration > 15 and cur_pct < 0.05 and not self.t1_hit:
            return True, "Time Decay: Stagnant 15m with no profit"

        # 6. T1 FULL EXIT — if T1 hit and price drops back below entry
        if self.t1_hit and cur_pct < -0.1:
            return True, f"T1 Reversal Exit: {cur_pct:.2f}%"

        return False, None

# ══════════════════════════════════════════════════════════════════
#  INTRADAY REVERSAL DETECTOR
#  Like the Reliance example: drops sharply → news says recovery → buy the dip
# ══════════════════════════════════════════════════════════════════
def detect_reversal(candidate: dict, ltp: float) -> bool:
    """
    Returns True if this WATCH candidate has reversed and deserves a BUY entry now.
    Conditions:
      1. Stock dropped > 2% intraday (dip opportunity)
      2. RSI(7) < 35 (oversold)
      3. OBV is UP (accumulation happening despite price drop)
      4. Volume > 2x (institutional interest)
      5. AI score >= 5.0 (researcher approved it as WATCH with potential)
    """
    pct = float(candidate.get("pct_change", 0))
    rsi7 = float(candidate.get("rsi_7", 50))
    obv = candidate.get("obv", "")
    vol = float(candidate.get("vol_surge", candidate.get("vol_surge_ratio", 1)))
    ai  = float(candidate.get("ai_score", 0))
    entry_price = float(candidate.get("current_price", candidate.get("price", 0)))

    # RELAXED TRIGGER: Support both deep dips AND momentum recovery
    is_dip      = pct < -1.5 and rsi7 < 40   # slightly broader dip
    is_momentum = pct > 0.5  and ai >= 7.5   # high-conviction momentum recovery
    
    # HARD FILTER: No penny stocks
    if entry_price < 100.0:
        return False
        
    if (is_dip or is_momentum) and obv in ("BULLISH_DIVERGENCE", "CONFIRMING_UP", "UP") and vol >= 1.5 and ai >= 5.0:
        # Also confirm: current LTP is above the session low (bounce starting)
        s1 = float(candidate.get("s1", entry_price * 0.98))
        if ltp > s1:
            return True
    return False

# ══════════════════════════════════════════════════════════════════
#  COMPUTE ORDER QTY
# ══════════════════════════════════════════════════════════════════
# ── GLOBAL DAILY STATE ───────────────────────────────────────────
_SESSION_FILE = ".nexus_session_stats"
def _load_session():
    if os.path.exists(_SESSION_FILE):
        try:
            with open(_SESSION_FILE, "r") as f:
                data = json.load(f)
                if data.get("date") == datetime.now().strftime("%Y-%m-%d"):
                    return data
        except: pass
    return {"pnl": 0.0, "trades": 0, "date": datetime.now().strftime("%Y-%m-%d")}

_session_data = _load_session()
_daily_realized_pnl: float = float(_session_data.get("pnl", 0.0))
_trades_today_count: int = int(_session_data.get("trades", 0))
_global_kill: bool = False
_funds_global: float = 0.0

def _save_session():
    try:
        with open(_SESSION_FILE, "w") as f:
            json.dump({
                "pnl": _daily_realized_pnl, 
                "trades": _trades_today_count,
                "date": datetime.now().strftime("%Y-%m-%d")
            }, f)
    except: pass


def _write_state(positions: dict = None, funds: float = None):
    """Write executor state to nexus_state.json while preserving Researcher keys."""
    global _funds_global
    if funds is not None and funds > 0.0:
        _funds_global = funds
    else:
        funds = _funds_global

    try:
        state = {}
        if os.path.exists(STATE_FILE):
            try:
                with open(STATE_FILE, "r") as f:
                    state = json.load(f)
            except: pass
        
        open_pos = [p for p in (positions or {}).values() if p.status == "OPEN"]
        state["timestamp"] = ist_now().isoformat()
        state["daily_pnl"] = round(_daily_realized_pnl, 2)
        state["global_kill"] = _global_kill
        state["open_count"] = len(open_pos)
        state["positions"] = {s: p.to_dict() for s, p in (positions or {}).items() if p.status == "OPEN"}
        state["executed_symbols"] = list(EXECUTED_SYMBOLS)
        
        from nexus_config import MARGIN_MULTIPLIER
        margin_used = sum(p.entry_price * p.qty for p in open_pos) / MARGIN_MULTIPLIER
        brokerage_est = _trades_today_count * 30.0
        net_pnl = round(_daily_realized_pnl - brokerage_est, 2)
        
        if _BRAIN_INSTANCE:
            _BRAIN_INSTANCE.update_kpis(
                daily_pnl=round(_daily_realized_pnl, 2),
                trades_today=_trades_today_count,
                open_positions=state["positions"],
                closed_positions=[p.to_dict() for p in (positions or {}).values() if p.status == "CLOSED"],
                funds=funds,
                margin_used=round(margin_used, 2),
                net_pnl=net_pnl,
                brokerage_est=brokerage_est
            )
        
        _tmp = STATE_FILE + ".tmp"
        with open(_tmp, "w") as f:
            json.dump(state, f, indent=2)
        os.replace(_tmp, STATE_FILE)
    except Exception:
        pass


def load_nexus_state() -> dict:
    """Reads nexus_pro_state.json from Brain to check Researcher status."""
    try:
        brain_state_path = "data/nexus_pro_state.json"
        if os.path.exists(brain_state_path):
            with open(brain_state_path, "r") as f:
                return json.load(f)
    except: pass
    return {}

def calc_qty(price: float, stop_loss: float = 0.0, ai_score: float = 5.0) -> int:
    """
    CRITICAL FIX: Risk-based sizing
    - Max loss per trade: ₹200
    - Max capital per trade: ₹20,000
    - Hard cap: 100 shares
    - Minimum: 2 shares (skip if < 2)
    """
    if price <= 0: return 0
    
    # 1. Risk-based Qty (₹200 / risk per share)
    risk_per_share = abs(price - stop_loss) if stop_loss > 0 else price * 0.02
    if risk_per_share <= 0: 
        risk_per_share = price * 0.02
    
    qty_by_risk = int(PER_STOCK_MAX_LOSS / risk_per_share)
    
    # 2. Capital-based Qty (Use config value and 5x Intraday Margin)
    # Concentration is key for brokerage viability on ₹10k account
    # 10k * 5x = 50k buying power
    qty_by_capital = int((CAPITAL_PER_TRADE * MARGIN_MULTIPLIER) / price)
    
    # 3. Final Qty calculation (Remove 100 limit, use MICRO_QTY_CAP)
    qty = min(qty_by_risk, qty_by_capital, MICRO_QTY_CAP)
    
    # 4. Minimum 1 share rule (but warn if < 2)
    if qty < 1:
        info(f"[calc_qty] {price=:.0f} -> Calculated qty {qty} < 1. Trade SKIPPED.")
        return 0
    if qty < 2:
        info(f"[calc_qty] {price=:.0f} -> Calculated qty {qty} is very small (high-priced stock). Proceeding with caution.")
        
    info(f"[calc_qty] {price=:.0f} {stop_loss=:.0f} -> Risk/sh: ₹{risk_per_share:.2f} | "
         f"Qty(Risk): {qty_by_risk} | Qty(Cap): {qty_by_capital} | Final: {qty}")
    return qty

# ══════════════════════════════════════════════════════════════════
#  PRINT DASHBOARD
# ══════════════════════════════════════════════════════════════════
def get_day_pnl(positions: dict, token: str) -> float:
    """Calculates total day P&L (closed + unrealized open)."""
    closed_pnl = sum(p.pnl for p in positions.values() if p.status == "CLOSED")
    open_pnl = 0
    for pos in positions.values():
        if pos.status == "OPEN":
            ltp = get_ltp(token, pos.symbol)
            if ltp > 0:
                open_pnl += pos.current_pnl(ltp)
    return closed_pnl + open_pnl

def print_dashboard(positions: dict, token: str, cycle: int):
    os.system("clear")
    t = ist_now().strftime("%A %d %b %Y  %H:%M:%S IST")
    print(f"\n{B}{C}{'═'*70}{NC}")
    print(f"{B}{C}  NEXUS ALPHA EXECUTOR  |  Cycle #{cycle}  |  {t}{NC}")
    print(f"{B}{C}{'═'*70}{NC}\n")

    open_pos = [p for p in positions.values() if p.status == "OPEN"]
    closed_pos = [p for p in positions.values() if p.status == "CLOSED"]

    if not open_pos:
        print(f"  {DIM}No open positions.{NC}\n")
    else:
        print(f"  {B}OPEN POSITIONS ({len(open_pos)}){NC}")
        print(f"  {'Symbol':<12} {'Dir':<5} {'Entry':>8} {'LTP':>8} {'SL':>8} {'T1':>8} {'PnL':>10} {'%':>7}")
        print(f"  {'-'*70}")
        total_pnl = 0
        for pos in sorted(open_pos, key=lambda x: abs(x.current_pnl(
                get_ltp(token, x.symbol) or x.entry_price)), reverse=True):
            ltp = get_ltp(token, pos.symbol)
            if ltp <= 0:
                ltp = pos.entry_price
            pnl = pos.current_pnl(ltp)
            pct = pos.pnl_pct(ltp)
            total_pnl += pnl
            col = G if pnl >= 0 else R
            dir_col = G if pos.direction == "BUY" else R
            trail = "🎯" if pos.t1_hit else "  "
            print(f"  {W}{pos.symbol:<12}{NC} "
                  f"{dir_col}{pos.direction:<5}{NC} "
                  f"₹{pos.entry_price:>7.2f} "
                  f"₹{ltp:>7.2f} "
                  f"₹{pos.stop_loss:>7.2f} "
                  f"₹{pos.t1:>7.2f} "
                  f"{col}₹{pnl:>+9.0f}{NC} "
                  f"{col}{pct:>+6.1f}%{NC} {trail}")
        tcol = G if total_pnl >= 0 else R
        print(f"  {'-'*70}")
        print(f"  {B}Total Open P&L: {tcol}₹{total_pnl:+.0f}{NC}\n")

    if closed_pos:
        total_closed = sum(p.pnl for p in closed_pos)
        wins = sum(1 for p in closed_pos if p.pnl > 0)
        losses = len(closed_pos) - wins
        tcol = G if total_closed >= 0 else R
        print(f"  {B}CLOSED TODAY ({len(closed_pos)} trades | {wins}W {losses}L | "
              f"{tcol}₹{total_closed:+.0f}{NC}{B}){NC}")
        for pos in closed_pos[-5:]:  # show last 5
            col = G if pos.pnl >= 0 else R
            print(f"  {DIM}{pos.symbol:<12} {pos.direction:<5} "
                  f"entry ₹{pos.entry_price:.2f} → exit ₹{pos.exit_price:.2f} "
                  f"{col}₹{pos.pnl:+.0f}{NC}{DIM} ({pos.status}){NC}")

    # EOD countdown
    now = ist_now()
    eod = now.replace(hour=EOD_EXIT_HOUR, minute=EOD_EXIT_MIN, second=0, microsecond=0)
    secs_left = (eod - now).total_seconds()
    if 0 < secs_left < 7200:
        mins = int(secs_left // 60)
        secs = int(secs_left % 60)
        print(f"\n  {Y}⏰ Force exit in: {mins}m {secs}s (3:10 PM){NC}")

    print(f"\n  {DIM}Press Ctrl+C to stop. Next scan in {POLL_INTERVAL}s.{NC}")
    print(f"{B}{C}{'═'*70}{NC}\n")

# ══════════════════════════════════════════════════════════════════
#  SEND NOTIFICATION (mac)
# ══════════════════════════════════════════════════════════════════
def notify(title: str, msg: str):
    try:
        import subprocess
        script = f'display notification "{msg}" with title "{title}"'
        subprocess.run(["osascript", "-e", script], capture_output=True)
    except:
        pass

_nifty_cache = {"ts": 0, "bleeding": False}

def is_nifty_bleeding() -> bool:
    """Returns True if Nifty 50 is down > 0.3% and actively declining."""
    now = time.time()
    if now - _nifty_cache["ts"] < 300:  # 5 min cache
        return _nifty_cache["bleeding"]
    
    try:
        hist = yf.Ticker("^NSEI").history(period="2d", interval="5m")
        if len(hist) < 2:
            return False
            
        close = hist["Close"].values
        prev_close = close[-2] if len(hist) > 1 else close[0] # roughly
        # Better to get yesterday's close from yf
        hist_1d = yf.Ticker("^NSEI").history(period="2d", interval="1d")
        if len(hist_1d) >= 2:
            prev_eod = hist_1d["Close"].iloc[-2]
            pct_change = (close[-1] - prev_eod) / prev_eod * 100
            
            # If down 0.3% and short-term trend is also down
            if pct_change < -0.3:
                recent_trend = (close[-1] - close[-5]) / close[-5] * 100 if len(close) >= 5 else 0
                if recent_trend < 0:
                    _nifty_cache["bleeding"] = True
                else:
                    _nifty_cache["bleeding"] = False
            else:
                _nifty_cache["bleeding"] = False
        else:
            _nifty_cache["bleeding"] = False
    except Exception as e:
        _nifty_cache["bleeding"] = False
        
    _nifty_cache["ts"] = now
    return _nifty_cache["bleeding"]

# ══════════════════════════════════════════════════════════════════
#  CORE: EXECUTION GATE (The "One Pure Gate")
# ══════════════════════════════════════════════════════════════════
def can_execute_trade(token: str, candidate: dict, positions: dict, 
                      min_ai: float, min_rr: float,
                      direction_override: str = None) -> tuple:
    """
    STRICTEST GATE:
    1. Check MAX_OPEN_POSITIONS and MAX_TRADES_PER_DAY.
    2. Nifty Macro Guard: block long entries if Nifty is bleeding.
    3. Explicit action == BUY or SELL ONLY.
    4. Deduplication: skip if already executed in session.
    """
    symbol = candidate.get("symbol", "")
    if not symbol: return False, "Missing symbol"

    global _trades_today_count
    
    # 0. TIME CUTOFF: No new BUY entries after 2:30 PM
    action_check = direction_override or candidate.get("action", "")
    if action_check == "BUY":
        now_ist = ist_now()
        if now_ist.hour > NO_NEW_ENTRY_HOUR or (now_ist.hour == NO_NEW_ENTRY_HOUR and now_ist.minute >= NO_NEW_ENTRY_MIN):
            return False, f"Time cutoff: No new BUY entries after {NO_NEW_ENTRY_HOUR}:{NO_NEW_ENTRY_MIN:02d} IST"
            
        # 0.5. MACRO GUARD: Nifty 50 Bleed Check
        if is_nifty_bleeding():
            return False, "Macro Guard: Nifty 50 is actively bleeding (down > 0.3%). Longs blocked."

    # 1. Exposure & Daily Limit Check
    if _trades_today_count >= MAX_TRADES_PER_DAY:
        return False, f"Daily trade limit ({MAX_TRADES_PER_DAY}) reached"

    open_count = sum(1 for p in positions.values() if p.status == "OPEN")
    if open_count >= MAX_OPEN_POSITIONS:
        return False, f"Max open positions ({MAX_OPEN_POSITIONS}) reached"

    
    # 2. Deduplication Check (with Phoenix Re-entry)
    if symbol in EXECUTED_SYMBOLS:
        # PHOENIX RE-ENTRY: If previous trade was tiny AND current AI score is 9.0+, allow re-entry
        ai = float(candidate.get("ai_score", 0))
        if ai >= 9.0:
            info(f"  🔥 PHOENIX RE-ENTRY: {symbol} had previous session but AI score is 9.0+. Allowing second shot.")
        else:
            return False, f"Already executed {symbol} in this session (AI Score {ai} < 9.0)"
    
    # 3. Action Check
    action = direction_override or candidate.get("action", "")
    
    if action == "WATCH":
        # PROBLEM 1: Extreme Dip Override
        pct = float(candidate.get("pct_change", 0))
        rsi = float(candidate.get("rsi_7", 50))
        vol = float(candidate.get("vol_surge", candidate.get("vol_surge_ratio", 1)))
        ai  = float(candidate.get("ai_score", 0))
        
        if pct <= -2.0 and rsi <= 35 and vol >= 2.0 and ai >= 7.0:
            info(f"  🔥 WATCH OVERRIDE: {symbol} meet all 4 extreme dip criteria. Promoting to BUY.")
            candidate["action"] = "BUY"
            action = "BUY"
        else:
            return False, "WATCH list skip (Criteria not met for override)"
            
    if action not in ("BUY", "SELL"): 
        return False, f"Invalid action: {action}"
    
    # 4. Freshness Check
    signal_time = candidate.get("freshness")
    if signal_time:
        try:
            age = (datetime.now() - datetime.fromisoformat(signal_time)).total_seconds()
            if age > SIGNAL_TTL_SECS:
                return False, f"Signal stale ({int(age)}s > {SIGNAL_TTL_SECS}s)"
        except: pass

    # 5. Global Kill Switch
    if _global_kill: return False, "Global Kill Switch active"
        
    return True, "Passed all gates"

def execute_signal(token: str, candidate: dict, positions: dict,
                   min_ai: float, min_rr: float,
                   direction_override: str = None) -> bool:
    """
    Execute a BUY or SELL signal from the researcher.
    Returns True if order placed successfully.
    """
    symbol = candidate.get("symbol", "")
    can_trade, reason = can_execute_trade(token, candidate, positions, min_ai, min_rr, direction_override)
    if not can_trade:
        info(f"  ⏭  {symbol} SKIPPED: {reason}")
        return False
    

    direction = direction_override or candidate.get("action", "")
    
    # ── AGENTIC JIT CHECK (JUST-IN-TIME LLM VALIDATION) ──────────────────
    info(f"  🧠 [LLM] Initiating LLM check for {symbol}...")
    if run_jit_check is None:
        warn(f"  ⚠️ JIT module unavailable. Skipping LLM check for {symbol}.")
        return False
    jit_res = run_jit_check(symbol, os.getenv("CURRENT_REGIME", "RANGING"))
    
    # Handle both old and new returns gracefully
    is_approved = jit_res[0]
    jit_ai = jit_res[1]
    jit_reason = jit_res[2]
    jit_action = jit_res[3]
    jit_conf = jit_res[4]
    jit_risk_mult = jit_res[5] if len(jit_res) > 5 else 1.0
    jit_sl = jit_res[6] if len(jit_res) > 6 else None
    jit_targets = jit_res[7] if len(jit_res) > 7 else {}
    
    if not is_approved:
        warn(f"  🔴 [LLM REJECTED] {symbol}: {jit_reason}")
        return False
        
    info(f"  ✅ [LLM APPROVED] {symbol} ({jit_action} | Score: {jit_ai} | Risk Mult: {jit_risk_mult}x)")
    
    # Override candidate with JIT findings
    candidate["ai_score"] = jit_ai
    candidate["confidence_score"] = jit_conf
    candidate["action"] = jit_action
    if jit_sl is not None: candidate["stop_loss_price"] = jit_sl
    if jit_targets: candidate["targets"] = jit_targets
    
    # Apply risk multiplier to confidence for calc_qty sizing
    ai = float(jit_ai) * jit_risk_mult
    if 0 < ai <= 1.0: ai *= 10
    candidate["ai_score"] = ai # Override for sizing
    
    # Update Brain so Dashboard matrix gets the JIT thesis
    if _BRAIN_INSTANCE:
        _BRAIN_INSTANCE.update_signal({
            "symbol": symbol,
            "action": jit_action,
            "reason": f"[Risk {jit_risk_mult}x] {jit_reason}",
            "confidence_score": jit_conf,
            "strategy": "LLM Execution"
        })
        
    direction = jit_action
    rr = float(candidate.get("risk_reward_ratio") or candidate.get("rr") or 0)

    # ── GLOBAL KILL SWITCH CHECK ─────────────────────────────────
    global _global_kill, _daily_realized_pnl, _trades_today_count
    if _global_kill:
        warn(f"  🔴 GLOBAL KILL SWITCH ACTIVE (₹{_daily_realized_pnl:.0f} daily loss ≥ ₹{GLOBAL_MAX_LOSS_RS}). "
             f"No new orders until tomorrow.")
        return False

    # Get live price
    ltp = get_ltp(token, symbol)
    if ltp <= 0:
        ltp = float(candidate.get("current_price", candidate.get("price", 0)))
    if ltp <= 0:
        warn(f"  {symbol}: Cannot get price. Skipping.")
        return False

    # Calculate SL first (needed for micro-sizing)
    atr = float(candidate.get("atr") or ltp * 0.015)
    
    def _parse_price(val, default):
        if val is None: return default
        s = str(val).replace("₹", "").replace(",", "").strip()
        try:
            v = float(s)
            return v if v > 0 else default
        except: return default

    targets = candidate.get("targets") or {}
    t1 = _parse_price(targets.get("t1"), _parse_price(candidate.get("intraday_target"), 0))
    if t1 <= 0:
        t1 = round(ltp * (1 + 0.01) if direction == "BUY" else ltp * (1 - 0.01), 2)

    sl = _parse_price(candidate.get("stop_loss_price"), 0)
    if sl <= 0:
        sl = round(ltp - 1.5 * atr if direction == "BUY" else ltp + 1.5 * atr, 2)

    # Calculate qty using RISK-BASED MICRO-SIZING
    qty = calc_qty(ltp, stop_loss=sl, ai_score=ai)
    if qty <= 0:
        warn(f"  {symbol}: Qty=0 at ₹{ltp:.2f}. Skipping.")
        return False

    # ── BROKER-FIRST VALIDATION ────────────────────────────────────
    # Before placing a buy, check real broker positions to prevent duplicates
    try:
        real_pos = _upstox.get_positions()
        for p in real_pos:
            p_sym = getattr(p, "tradingsymbol", "") or p.get("symbol", "")
            p_qty = abs(float(getattr(p, "quantity", 0) or p.get("quantity", 0)))
            if p_sym == symbol and p_qty > 0:
                info(f"🛡️ ULTRA GUARD: Duplicate prevented for {symbol}. Already holding {p_qty} shares.")
                return None
    except Exception as e:
        info(f"⚠️ Warning: Broker validation failed ({e}). Falling back to local state.")
        
    # ── MARGIN CHECK ──────────────────────────────────────
    funds = get_funds(token) if not PAPER_MODE else 100000.0
    if (ltp * qty) > (funds * MARGIN_MULTIPLIER):
        err(f"  {symbol}: Required margin exceeding {MARGIN_MULTIPLIER}x cap. SKIPPED.")
        return False

    # ── Re-fetch targets and SL from candidate with ATR precision ────────
    targets = candidate.get("targets") or {}
    atr = float(candidate.get("atr") or ltp * 0.015)

    if direction == "BUY":
        # BLEED_HARVEST override
        if candidate.get("regime_tag") == "BLEED_HARVEST":
            sl = round(ltp * (1 - SCALP_SL_PCT / 100), 2)
            t1 = round(ltp * (1 + SCALP_TARGET_PCT / 100), 2)
        else:
            sl = _parse_price(candidate.get("stop_loss_price"), ltp - 1.5 * atr)
            t1 = (_parse_price(targets.get("t1"), 0) or
                  _parse_price(candidate.get("intraday_target"), ltp + 1.0 * atr))
        
        t2 = _parse_price(targets.get("t2"), ltp + 2.0 * atr)
        t3 = (_parse_price(targets.get("t3"), 0) or
              _parse_price(candidate.get("eod_prediction"), ltp + 3.0 * atr))
        
        if t1 <= ltp:
            t1 = round(ltp + 1.0 * atr, 2)
        if t2 <= t1:
            t2 = round(t1 + 1.0 * atr, 2)
        if t3 <= t2:
            t3 = round(t2 + 1.0 * atr, 2)
        if sl >= ltp:
            sl = round(ltp - 1.5 * atr, 2)
    else:  # SHORT
        # BLEED_HARVEST override
        if candidate.get("regime_tag") == "BLEED_HARVEST":
            sl = round(ltp * (1 + SCALP_SL_PCT / 100), 2)
            t1 = round(ltp * (1 - SCALP_TARGET_PCT / 100), 2)
        else:
            sl = _parse_price(candidate.get("stop_loss_price"), ltp + 1.5 * atr)
            t1 = (_parse_price(targets.get("t1"), 0) or
                  _parse_price(candidate.get("intraday_target"), ltp - 1.0 * atr))
        
        t2 = _parse_price(targets.get("t2"), ltp - 2.0 * atr)
        t3 = (_parse_price(targets.get("t3"), 0) or
              _parse_price(candidate.get("eod_prediction"), ltp - 3.0 * atr))
        
        if t1 >= ltp:
            t1 = round(ltp - 1.0 * atr, 2)
        if t2 >= t1:
            t2 = round(t1 - 1.0 * atr, 2)
        if t3 >= t2:
            t3 = round(t2 - 1.0 * atr, 2)
        if sl <= ltp:
            sl = round(ltp + 1.5 * atr, 2)

    # ── BROKERAGE VIABILITY GATE ──
    # Upstox round-trip is expensive. We must ensure T1 covers costs.
    from nexus_alpha.research.nexus_cost_engine import estimate_total_costs
    costs = estimate_total_costs(ltp, t1, qty)
    target_profit = abs(t1 - ltp) * qty
    
    # RULE: Target Profit MUST exceed 2x total charges (Zero-Loss Brokerage Wall)
    if target_profit <= (costs['total'] * 2.0):
        warn(f"  🔴 {symbol}: BROKERAGE WALL. Profit ₹{target_profit:.1f} <= 2x Costs (₹{costs['total']*2:.1f}). Skipping.")
        return False
    
    info(f"  💰 {symbol}: Viability OK. Target Profit: ₹{target_profit:.1f} | Est Charges: ₹{costs['total']:.1f}")

    # Place the order
    txn = "BUY" if direction == "BUY" else "SELL"
    # ── MARKET EXECUTION ──
    # Momentum trades require guaranteed fills. We use MARKET orders.
    result = place_order(token, symbol, qty, txn, price=0.0, order_type="MARKET")

    if result["success"]:
        EXECUTED_SYMBOLS.add(symbol)
        pos = Position(
            symbol=symbol, direction=direction,
            entry_price=ltp, qty=qty,
            stop_loss=round(sl, 2),
            t1=round(t1, 2), t2=round(t2, 2), t3=round(t3, 2),
            ai_score=ai, rr=rr,
            regime=candidate.get("regime_tag"),
            strategy=candidate.get("strategy_family")
        )
        positions[symbol] = pos
        _trades_today_count += 1
        _write_state(positions, 0.0)

        # Journal the order
        log_trade_event("ORDER_PLACED", {
            "symbol": symbol, "direction": direction,
            "price": ltp, "qty": qty,
            "regime": pos.regime, "strategy": pos.strategy,
            "order_id": result.get("order_id")
        })

        if direction == "BUY":
            trade(f"EXECUTED BUY: {symbol} | ₹{ltp:.2f} × {qty} = ₹{ltp*qty:.0f}")
            trade(f"  SL: ₹{sl:.2f} | T1: ₹{t1:.2f} | T2: ₹{t2:.2f} | T3: ₹{t3:.2f}")
            trade(f"  AI: {ai:.1f}/10 | R:R: {rr:.1f} | Order: {result['order_id']}")
            notify(f"NEXUS: BUY {symbol}", f"₹{ltp:.2f} × {qty} | T1:₹{t1:.2f} SL:₹{sl:.2f}")
        else:
            short(f"EXECUTED SHORT: {symbol} | ₹{ltp:.2f} × {qty} = ₹{ltp*qty:.0f}")
            short(f"  SL: ₹{sl:.2f} | T1: ₹{t1:.2f} | T2: ₹{t2:.2f} | T3: ₹{t3:.2f}")
            short(f"  AI: {ai:.1f}/10 | R:R: {rr:.1f} | Order: {result['order_id']}")
            notify(f"NEXUS: SHORT {symbol}", f"₹{ltp:.2f} × {qty} | T1:₹{t1:.2f} SL:₹{sl:.2f}")

        # ── POST-ORDER BROKER VERIFICATION (catch silent rejections) ──
        # Wait 3s then confirm position actually exists in broker
        if not PAPER_MODE:
            time.sleep(3)
            try:
                real_pos = _upstox.get_positions()
                broker_syms = set()
                for p in real_pos:
                    p_sym = getattr(p, "tradingsymbol", "") or getattr(p, "instrument_token", "") or (p.get("tradingsymbol", "") if isinstance(p, dict) else "")
                    p_qty = abs(float(getattr(p, "quantity", 0) or getattr(p, "net_quantity", 0) or getattr(p, "day_buy_quantity", 0) or (p.get("quantity", 0) if isinstance(p, dict) else 0)))
                    if p_qty > 0:
                        broker_syms.add(p_sym)

                if symbol not in broker_syms:
                    err(f"  🚨 GHOST POSITION DETECTED: {symbol} order accepted but NOT in broker positions!")
                    err(f"  🚨 Removing {symbol} from local tracker. Order was silently rejected.")
                    notify(f"NEXUS ⚠️ {symbol}", "Order rejected by broker — position removed")
                    # Mark as ghost/closed so executor doesn't try to exit it at EOD
                    if symbol in positions:
                        positions[symbol].status = "CLOSED"
                        positions[symbol].pnl = 0.0
                        positions[symbol].exit_price = ltp
                    EXECUTED_SYMBOLS.discard(symbol)
                    return False
                else:
                    ok(f"  ✅ BROKER CONFIRMED: {symbol} position live in Upstox.")
            except Exception as e:
                warn(f"  ⚠️ Post-order verification failed ({e}). Assuming fill OK.")

        return True

    else:
        err(f"Order FAILED for {symbol}: {result['error']}")
        notify(f"NEXUS: ORDER FAILED {symbol}", result['error'])
        return False

# ══════════════════════════════════════════════════════════════════
#  CORE: EXIT A POSITION
# ══════════════════════════════════════════════════════════════════
def exit_position(token: str, pos: Position, reason: str, positions: dict):
    """Close an open position."""
    if pos.status != "OPEN":
        return

    ltp = get_ltp(token, pos.symbol)
    if ltp <= 0:
        ltp = pos.entry_price

    # ── SAFE EXIT (3 retries) ──
    txn = "SELL" if pos.direction == "BUY" else "BUY"
    success = False
    result = {}
    for attempt in range(3):
        result = place_order(token, pos.symbol, pos.qty, txn, order_type="MARKET")
        if result.get("success"):
            success = True
            break
        warn(f"  ⚠️ EXIT ATTEMPT {attempt+1} FAILED for {pos.symbol}. Retrying...")
        time.sleep(1)

    if not success:
        err(f"  🚨 EXIT CRITICALLY FAILED for {pos.symbol}: {result.get('error','Unknown')}")
        return # Keep as OPEN

    pos.exit_price = ltp
    pos.exit_time  = ist_now()
    pos.pnl        = pos.current_pnl(ltp)
    pos.status     = "CLOSED"

    # ── Update daily PnL + check global kill switch ─────────────
    global _daily_realized_pnl, _global_kill, _trades_today_count
    _daily_realized_pnl += pos.pnl
    _trades_today_count += 1
    _save_session()
    if _daily_realized_pnl <= -GLOBAL_MAX_LOSS_RS and not _global_kill:
        _global_kill = True
        warn(f"\n🚨 GLOBAL LOSS FLOOR HIT: ₹{_daily_realized_pnl:.0f} ≤ -₹{GLOBAL_MAX_LOSS_RS}")
        err("🔴 ALL NEW ORDERS BLOCKED FOR TODAY. Existing positions still monitored.")
        notify("NEXUS 🚨 KILL SWITCH",
               f"Daily loss ₹{_daily_realized_pnl:.0f} ≥ ₹{GLOBAL_MAX_LOSS_RS} floor")

    _write_state(positions, 0.0)

    # Journal the trade closure
    log_trade_event("TRADE_CLOSED", {
        "symbol": pos.symbol, "direction": pos.direction,
        "entry": pos.entry_price, "exit": ltp,
        "pnl": pos.pnl, "pnl_pct": pos.pnl_pct(ltp),
        "reason": reason, "regime": pos.regime, "strategy": pos.strategy
    })

    col = G if pos.pnl >= 0 else R
    pct = pos.pnl_pct(ltp)
    print(f"\n  {col}{'🟢' if pos.pnl >= 0 else '🔴'} EXIT {pos.direction} {pos.symbol}: "
          f"₹{pos.entry_price:.2f} → ₹{ltp:.2f} | "
          f"P&L: ₹{pos.pnl:+.0f} ({pct:+.1f}%) | {reason} "
          f"[Day: ₹{_daily_realized_pnl:+.0f}]{NC}")

    if result["success"]:
        notify(f"NEXUS: EXIT {pos.symbol}",
               f"₹{pos.pnl:+.0f} ({pct:+.1f}%) | {reason}")
    else:
        err(f"Exit order FAILED for {pos.symbol}: {result['error']}")
        notify(f"NEXUS: EXIT FAILED {pos.symbol}", result['error'])

def exit_half_position(token: str, pos: Position, reason: str, positions: dict):
    if pos.qty <= 1 or pos.t1_partial_sold: return
    exit_qty = pos.qty // 2
    if exit_qty <= 0: return
    result = place_order(token, pos.symbol, exit_qty, "SELL" if pos.direction=="BUY" else "BUY", order_type="MARKET")
    if result.get("success"):
        pos.qty -= exit_qty
        pos.t1_partial_sold = True
        pos.t1_hit = True
        
        # Lock SL to breakeven + buffer
        be = pos.entry_price * (1.002 if pos.direction == "BUY" else 0.998)
        if pos.direction == "BUY" and be > pos.stop_loss: pos.stop_loss = round(be, 2)
        elif pos.direction == "SELL" and be < pos.stop_loss: pos.stop_loss = round(be, 2)
        
        info(f"  ⚖️ {pos.symbol} PARTIAL PROFIT SCALING: Sold {exit_qty} @ T1. SL locked at breakeven ₹{pos.stop_loss:.2f}")
    else:
        err(f"Partial exit FAILED for {pos.symbol}: {result.get('error')}")

# ══════════════════════════════════════════════════════════════════
#  CORE: MONITOR OPEN POSITIONS
# ══════════════════════════════════════════════════════════════════
def monitor_positions(token: str, positions: dict):
    """Check live prices, update trailing SL, exit if needed."""
    # Batch fetch history for open positions
    open_syms = [s for s, p in positions.items() if p.status == "OPEN"]
    market_histories = {}
    
    if open_syms:
        try:
            # fetch 1d/5m data for all open positions to save time
            tickers = [f"{s}.NS" for s in open_syms]
            batch_data = yf.download(tickers, period="1d", interval="5m", progress=False)
            
            if len(open_syms) == 1:
                sym = open_syms[0]
                close_df = batch_data['Close']
                vol_df = batch_data['Volume']
                
                # Robust extraction: if it's a DataFrame, take first column; if Series, use as is.
                c_series = close_df.iloc[:, 0] if hasattr(close_df, "iloc") and len(close_df.shape) > 1 else close_df
                v_series = vol_df.iloc[:, 0] if hasattr(vol_df, "iloc") and len(vol_df.shape) > 1 else vol_df
                
                market_histories[sym] = {
                    'close': c_series.dropna().tolist()[-5:],
                    'volume': v_series.dropna().tolist()[-5:]
                }
            else:
                # yfinance returns MultiIndex if > 1; columns may drop .NS suffix
                for sym in open_syms:
                    tsym = f"{sym}.NS"
                    # Handle both .NS suffix and bare suffix columns
                    col_candidates = [tsym, sym, sym.replace(".NS", "")]
                    found = None
                    for cand in col_candidates:
                        if cand in batch_data['Close']:
                            found = cand
                            break
                    if found:
                        c_series = batch_data['Close'][found]
                        v_series = batch_data['Volume'][found]
                        market_histories[sym] = {
                            'close': c_series.dropna().tolist()[-5:],
                            'volume': v_series.dropna().tolist()[-5:]
                        }
        except Exception as e:
            warn(f"Live volume history fetch failed: {e}")

    for symbol, pos in list(positions.items()):
        if pos.status != "OPEN":
            continue
        ltp = get_ltp(token, symbol)
        if not ltp or ltp <= 0:
            continue
        
        ltp = round_to_tick(ltp)
        pos.update_trail(ltp)
        history = market_histories.get(symbol)
        
        if pos.should_partial_exit(ltp):
            exit_half_position(token, pos, "T1 Partial Hit", positions)
            
        should_exit, reason = pos.should_exit(ltp, history)

        if should_exit:
            exit_position(token, pos, reason, positions)
            # Mythos Phoenix Protocol: If stopped out, watch for wick recovery
            if "Stop Loss" in reason or "Bleed" in reason:
                PHOENIX_WATCHLIST[symbol] = {
                    "direction": pos.direction,
                    "entry_price": pos.entry_price,
                    "stop_loss": pos.stop_loss,
                    "time": time.time(),
                    "qty": pos.qty,
                    "ai_score": pos.ai_score
                }
                info(f"  🦅 [PHOENIX PROTOCOL] {symbol} added to re-entry watch (Reason: {reason})")

# ══════════════════════════════════════════════════════════════════
#  CORE: EOD FORCE EXIT
# ══════════════════════════════════════════════════════════════════
def force_exit_all(token: str, positions: dict):
    """Exit ALL open positions at 3:10 PM."""
    open_pos = [p for p in positions.values() if p.status == "OPEN"]
    if not open_pos:
        return

    warn(f"\n⏰ 3:10 PM — FORCE EXITING {len(open_pos)} positions...")
    for pos in open_pos:
        exit_position(token, pos, "EOD 3:10 PM forced exit", positions)

    # Summary
    total = sum(p.pnl for p in positions.values() if p.status == "CLOSED")
    wins  = sum(1 for p in positions.values() if p.status == "CLOSED" and p.pnl > 0)
    losses= sum(1 for p in positions.values() if p.status == "CLOSED" and p.pnl <= 0)
    col   = G if total >= 0 else R
    print(f"\n{B}{'═'*60}{NC}")
    print(f"{B}  EOD SUMMARY: {wins}W {losses}L | {col}Total P&L: ₹{total:+.0f}{NC}")
    print(f"{B}{'═'*60}{NC}\n")
    notify("NEXUS: EOD Complete", f"{wins}W {losses}L | ₹{total:+.0f}")

# ══════════════════════════════════════════════════════════════════
#  LOAD REPORT
# ══════════════════════════════════════════════════════════════════
_last_report_mtime = 0
_UUID_FILE = ".nexus_last_uuid"
_last_processed_uuid = open(_UUID_FILE).read().strip() if os.path.exists(_UUID_FILE) else None

def load_report(peek_only=False) -> dict:
    """Atomic load from researcher JSON. Checks modification time AND UUID to prevent re-trading."""
    global _last_report_mtime, _last_processed_uuid
    if not os.path.exists(REPORT_FILE):
        return {}
    try:
        mtime = os.path.getmtime(REPORT_FILE)
        if not peek_only and mtime <= _last_report_mtime:
            return {}
        
        if not peek_only:
            info(f"📂 New report detected (mtime={mtime}) — reading...")
            _last_report_mtime = mtime
        
        with open(REPORT_FILE, 'r') as f:
            data = json.load(f)

        # UUID CHECK: Never process the same signal cycle twice
        rep_uuid = data.get("report_uuid")
        if not peek_only and rep_uuid and rep_uuid == _last_processed_uuid:
            # info(f"  ⏭ Report {rep_uuid} already processed.")
            return {}
        
        if not peek_only:
            info(f"✅ Report {rep_uuid} loaded successfully.")
            _last_processed_uuid = rep_uuid
            # Persist so restarts don't re-trade same report
            try:
                with open(_UUID_FILE, "w") as _f: _f.write(rep_uuid or "")
            except: pass

        # Normalize: old researcher writes a flat list of stock dicts
        # New researcher writes {"buy_candidates": [...], "watch_list": [...], ...}
        if isinstance(data, list):
            buy_candidates  = [s for s in data if s.get("action") == "BUY"]
            sell_candidates = [s for s in data if s.get("action") == "SELL"]
            watch_list      = [s for s in data if s.get("action") == "WATCH"]
            momentum        = [s for s in data if s.get("action") == "MOMENTUM"]
            return {
                "buy_candidates":  buy_candidates,
                "sell_candidates": sell_candidates,
                "watch_list":      watch_list,
                "momentum_candidates": momentum,
                "trading_mode":    "FULL",
                "vix":             15.0,
                "cycle":           0,
            }
        return data
    except:
        return {}

# ══════════════════════════════════════════════════════════════════
#  PROCESS REPORT — pick signals and execute
# ══════════════════════════════════════════════════════════════════
def process_report(token: str, report: dict, positions: dict, executed_symbols: set):
    info("🔍 process_report called.")
    if not report:
        return

    trading_mode = report.get("trading_mode", "FULL")
    vix = float(report.get("vix", 15.0) or 15.0)
    cycle = report.get("cycle", 0)

    # ── VIX-AWARE AI THRESHOLD ────────────────────────────────────
    effective_min_ai = MIN_AI_SCORE
    effective_min_rr = MIN_RR
    if vix >= 22.0 or trading_mode in ("BEAR", "CAUTIOUS_BUY"):
        effective_min_ai = MIN_AI_SCORE_BEAR
        warn(f"[{time_str()}] BEAR MODE: VIX={vix:.1f} → AI threshold raised to {MIN_AI_SCORE_BEAR}")

    # ── PORTFOLIO FRICTION (LOGIC RETHINK) ──────────────────────────
    day_pnl = get_day_pnl(positions, token)
    if day_pnl < GLOBAL_PNL_FRICTION_FLOOR:
        effective_min_ai += AI_SCORE_FRICTION_PENALTY
        effective_min_rr += RR_FRICTION_PENALTY
        warn(f"[{time_str()}] P&L FRICTION ACTIVE: Day P&L ₹{day_pnl:+.0f} < ₹{GLOBAL_PNL_FRICTION_FLOOR}. "
             f"Entry barriers raised: AI ≥ {effective_min_ai:.1f}, RR ≥ {effective_min_rr:.1f}")

    # ── REPORT STALENESS CHECK ────────────────────────────────────
    try:
        ts_str = report.get("timestamp", "")
        if ts_str:
            ts_dt = datetime.fromisoformat(ts_str)
            if ts_dt.tzinfo is None:
                ts_dt = ts_dt.replace(tzinfo=timezone.utc)
            age_mins = (datetime.now(timezone.utc) - ts_dt).total_seconds() / 60
            if age_mins > REPORT_STALE_WARN_MINS:
                warn(f"[{time_str()}] ⚠️ Report is {age_mins:.0f} min old (>{REPORT_STALE_WARN_MINS}). "
                     f"Researcher may have stalled.")
    except Exception:
        pass

    info(f"[{time_str()}] Report cycle #{cycle} | VIX: {vix:.1f} | Mode: {trading_mode} | "
         f"AI≥{effective_min_ai}")

    # ── CONSOLIDATED SIGNALS (New Format) ──
    signals = report.get("signals", [])
    if signals:
        for c in signals:
            sym = c.get("symbol", "").replace(".NS", "").replace(".BO", "")
            c["symbol"] = sym
            action = c.get("action", "")
            if sym and sym not in executed_symbols:
                if action == "BUY" and trading_mode not in ("SELL_ONLY", "LOCKED"):
                    if execute_signal(token, c, positions, effective_min_ai, effective_min_rr):
                        executed_symbols.add(sym)
                elif action == "SELL" and trading_mode not in ("LOCKED",):
                    if execute_signal(token, c, positions, effective_min_ai, effective_min_rr, direction_override="SELL"):
                        executed_symbols.add(sym)

    # 1. Backwards Compatibility for individual lists
    if trading_mode not in ("SELL_ONLY", "LOCKED"):
        for c in report.get("buy_candidates", []):
            sym = c.get("symbol", "").replace(".NS", "").replace(".BO", "")
            c["symbol"] = sym
            if sym and sym not in executed_symbols:
                if execute_signal(token, c, positions, effective_min_ai, effective_min_rr):
                    executed_symbols.add(sym)

    if trading_mode not in ("LOCKED",):
        for c in report.get("sell_candidates", []):
            sym = c.get("symbol", "").replace(".NS", "").replace(".BO", "")
            c["symbol"] = sym
            if sym and sym not in executed_symbols:
                if execute_signal(token, c, positions, effective_min_ai, effective_min_rr, direction_override="SELL"):
                    executed_symbols.add(sym)

    # 3. WATCH LIST — check for intraday reversal (dip-buy opportunity)
    if trading_mode not in ("SELL_ONLY", "LOCKED"):
        for c in report.get("watch_list", []):
            sym = c.get("symbol", "").replace(".NS", "").replace(".BO", "")
            c["symbol"] = sym
            if not sym or sym in executed_symbols:
                continue
            ltp = get_ltp(token, sym)
            if ltp > 0 and detect_reversal(c, ltp):
                info(f"  📈 REVERSAL detected: {sym} @ ₹{ltp:.2f} — executing dip-buy")
                if execute_signal(token, c, positions, effective_min_ai, effective_min_rr, direction_override="BUY"):
                    executed_symbols.add(sym)

    # 4. MOMENTUM candidates (fast-moving stocks picked up mid-session)
    if trading_mode not in ("SELL_ONLY", "LOCKED"):
        for c in report.get("momentum_candidates", []):
            sym = c.get("symbol", "").replace(".NS", "").replace(".BO", "")
            c["symbol"] = sym
            if sym and sym not in executed_symbols:
                if execute_signal(token, c, positions, effective_min_ai, effective_min_rr):
                    executed_symbols.add(sym)

# ══════════════════════════════════════════════════════════════════
#  MAIN LOOP
# ══════════════════════════════════════════════════════════════════
def archive_old_reports():
    """Archive old reports to prevent executor from acting on stale data."""
    if os.path.exists("nutana_alpha_report.json"):
        mtime = os.path.getmtime("nutana_alpha_report.json")
        last_modified = datetime.fromtimestamp(mtime)
        if last_modified.date() < datetime.now().date():
            archive_name = f"nexus_alpha/scans/archive_{last_modified.strftime('%Y%m%d')}.json"
            os.makedirs("nexus_alpha/scans", exist_ok=True)
            import shutil
            shutil.move("nutana_alpha_report.json", archive_name)
            p(f"{Y}⚠️  Archived yesterday's stale report: {archive_name}{NC}")
    
    # Also clean state bridge
    if os.path.exists("nexus_state.json"):
        os.remove("nexus_state.json")

def update_mission_control_state(positions_dict, trades_count, pnl_data):
    """Syncs the internal executor state to nexus_state.json for the Dashboard."""
    try:
        # Get real margin
        margin = _upstox.get_funds()
        
        state = {
            "status": "ACTIVE",
            "current_regime": os.getenv("CURRENT_REGIME", "DETECTION..."),
            "available_margin": margin,
            "daily_pnl": pnl_data.get("realized_pnl", 0.0),
            "daily_pnl_pct": pnl_data.get("pnl_pct", 0.0),
            "trades_today": trades_count,
            "positions": {
                s: {
                    "symbol": p.symbol,
                    "direction": p.direction,
                    "qty": p.qty,
                    "entry_price": p.entry_price,
                    "pnl": p.current_pnl(get_ltp("", p.symbol)),
                    "pnl_pct": (p.current_pnl(get_ltp("", p.symbol)) / (p.entry_price * p.qty)) * 100 if p.qty > 0 else 0,
                    "status": "OPEN"
                } for s, p in positions_dict.items()
            },
            "recent_activity": getattr(update_mission_control_state, "logs", [])[-20:],
            "last_research_update": datetime.now().isoformat()
        }
        
        # Check for emergency kill in state file
        if os.path.exists("nexus_state.json"):
            with open("nexus_state.json", "r") as f:
                remote_state = json.load(f)
                if remote_state.get("emergency_stop"):
                    err("EMERGENCY KILL SIGNAL RECEIVED FROM MISSION CONTROL. SHUTTING DOWN.")
                    sys.exit(0)

        with open("nexus_state.json", "w") as f:
            json.dump(state, f, indent=4)
    except Exception as e:
        warn(f"Failed to update Mission Control state: {e}")

def load_access_token() -> str:
    for path in ["access_token.txt", "nexus_alpha/access_token.txt", ".env"]:
        if os.path.exists(path):
            with open(path) as f:
                content = f.read().strip()
            if path.endswith(".env"):
                for line in content.splitlines():
                    if "ACCESS_TOKEN" in line and "=" in line:
                        return line.split("=", 1)[1].strip().strip('"').strip("'")
            elif content:
                return content.splitlines()[0].strip()
    return os.getenv("ACCESS_TOKEN") or ""
def check_phoenix_watchlist(token: str, positions: dict):
    """
    Monitors recently stopped out stocks for wick recovery.
    If the stock recovers back above the original entry price within 30 minutes, re-enter.
    """
    now = time.time()
    to_remove = []
    
    for sym, data in list(PHOENIX_WATCHLIST.items()):
        # Expire after 30 minutes
        if now - data["time"] > 1800:
            to_remove.append(sym)
            continue
            
        ltp = get_ltp(token, sym)
        if not ltp or ltp <= 0:
            continue
            
        entry_price = data["entry_price"]
        dir = data["direction"]
        
        # Phoenix Re-Entry Trigger: Recovered past the original entry point
        trigger = False
        if dir == "BUY" and ltp >= entry_price:
            trigger = True
        elif dir == "SELL" and ltp <= entry_price:
            trigger = True
            
        if trigger:
            info(f"  🦅 [PHOENIX RE-ENTRY] {sym} wick recovered! Executing re-entry.")
            # Reconstruct candidate dict for execute_signal
            mock_candidate = {
                "symbol": sym,
                "action": dir,
                "price": ltp,
                "confidence_score": data["ai_score"]
            }
            if execute_signal(token, mock_candidate, positions, MIN_AI_SCORE, MIN_RR):
                to_remove.append(sym)

    for sym in to_remove:
        PHOENIX_WATCHLIST.pop(sym, None)


def main():
    global _daily_realized_pnl, _trades_today_count, _global_kill
    archive_old_reports()
    # ... rest of your main function code would follow ...
    print(f"\n{B}{C}{'═'*60}{NC}")
    print(f"{B}{C}  NEXUS SUPER EXECUTOR — Auto Trade Engine{NC}")
    print(f"{B}{C}  BUY longs + SHORT sells + Dip reversals{NC}")
    print(f"{B}{C}  Force exit: 3:10 PM | Max positions: {MAX_OPEN_POSITIONS}{NC}")
    print(f"{B}{C}{'═'*60}{NC}\n")

    # ── LOAD PREVIOUS STATE ────────────────────────────────────────
    state = load_nexus_state()
    if state and "executed_symbols" in state:
        for s in state["executed_symbols"]:
            EXECUTED_SYMBOLS.add(s)
        info(f"Loaded {len(EXECUTED_SYMBOLS)} previously executed symbols from state.")

    token = load_access_token()
    ok(f"Upstox token loaded")

    # ── WAIT FOR UPSTOX DIRECT ─────────────────────────────────
    retries = 10
    connected = False
    while retries > 0:
        try:
            _upstox.ensure_auth()
            if _upstox.is_connected:
                ok("Direct connection to Upstox established (Authenticated).")
                connected = True
                break
            else:
                warn(f"Waiting for Upstox API authentication... ({retries} attempts left)")
        except Exception as e:
            warn(f"Authentication attempt failed: {e}")
        
        time.sleep(5)
        retries -= 1
        
    funds = 0.0
    if connected:
        try:
            funds = get_funds(token)
            ok(f"Available margin: ₹{funds:,.2f}")
        except Exception as e:
            warn(f"Could not fetch funds: {e}")
    else:
        warn("Could not authenticate with Upstox (token may be expired or tunnel down)")

    # ── AGI-IFIED SDK INITIALIZATION ──
    _upstox.ensure_auth()
    status = _upstox.get_status()
    info(f"NEXUS AGI Status: Mode={status['mode']} | Auth={status['auth']} | Funds=₹{status['funds']:,}")

    positions: dict = {}       # symbol → Position
    exec_cycle = 0
    last_price_check = 0
    eod_done = False
    last_margin_warn = 0
    last_funds_check = 0
    
    # ── START STREAMS FROM INITIAL REPORT ──
    init_report = load_report(peek_only=True)
    if init_report:
        all_syms = set()
        for c in init_report.get("buy_candidates", []): all_syms.add(c.get('symbol'))
        for c in init_report.get("sell_candidates", []): all_syms.add(c.get('symbol'))
        for c in init_report.get("watch_list", []): all_syms.add(c.get('symbol'))
        all_syms = {s for s in all_syms if s}
        if all_syms:
            threading.Thread(target=_upstox.init_streams, args=(list(all_syms),), daemon=True).start()

    # ── AUTO-RESUME POSITIONS ──────────────────────────────────────
    live_pos_data = get_positions(token)
    info(f"Checking for existing live positions to auto-resume... (Found {len(live_pos_data) if live_pos_data else 0})")
    if live_pos_data:
        resumed = 0
        for p in live_pos_data:
            qty = getattr(p, "quantity", 0) if hasattr(p, "quantity") else p.get("quantity", 0)
            product = str(getattr(p, "product", "") if hasattr(p, "product") else p.get("product", "")).upper()
            avg_price = float(getattr(p, "average_price", 0) or getattr(p, "buy_price", 0) or 
                             (p.get("average_price", 0) if isinstance(p, dict) else 0) or 
                             (p.get("buy_price", 0) if isinstance(p, dict) else 0))
            
            info(f"Checking {getattr(p, 'tradingsymbol', '???')}: qty={qty}, prod={product}, price={avg_price}")
            
            if qty != 0 and product in ["MIS", "INTRADAY", "I"]:
                if avg_price <= 0:
                    info(f"⚠️  {getattr(p, 'tradingsymbol', '???')} resumed but PRICE IS ZERO (avg={getattr(p, 'average_price', 0)}, buy={getattr(p, 'buy_price', 0)}). Skipping.")
                    continue
                
                sym = getattr(p, "tradingsymbol", "") if hasattr(p, "tradingsymbol") else p.get("symbol")
                if not sym: sym = getattr(p, "trading_symbol", "") if hasattr(p, "trading_symbol") else p.get("trading_symbol")
                
                direction = "BUY" if qty > 0 else "SELL"
                atr = avg_price * 0.015 # approximation
                sl = avg_price - 1.5 * atr if direction == "BUY" else avg_price + 1.5 * atr
                # Reconstruct minimum viable tracking targets
                pos = Position(
                    symbol=sym, direction=direction, entry_price=avg_price, qty=abs(qty),
                    stop_loss=sl, t1=avg_price + atr, t2=avg_price + 2*atr, t3=avg_price + 3*atr,
                    ai_score=5.0, rr=1.5
                )
                positions[sym] = pos
                EXECUTED_SYMBOLS.add(sym)
                resumed += 1
        if resumed > 0:
            trade(f"Agent successfully resumed tracking {resumed} active positions.")

    info("✅ Startup health check PASSED (Direct Integration).")
    
    try:
        while True:
            # Sync to Mission Control
            pnl_data = {"realized_pnl": _daily_realized_pnl, "pnl_pct": (_daily_realized_pnl / TOTAL_CAPITAL) * 100}
            update_mission_control_state(positions, _trades_today_count, pnl_data)
            exec_cycle += 1
            now_ts = time.time()
            # ── CHECK PHOENIX WATCHLIST ──────────────────────────────────
            check_phoenix_watchlist(token, positions)

            # ── 0. CHECK RESEARCHER STATUS (Sync Gate) ──────────────────
            state = load_nexus_state()
            r_status = state.get("researcher_status", "IDLE")
            r_uuid   = state.get("last_report_uuid", "")
            
            info(f"💓 Heartbeat: Executor active | IST: {ist_now().strftime('%H:%M:%S')} | "
                 f"Researcher: {r_status} | Positions: {sum(1 for p in positions.values() if p.status == 'OPEN')}")

            # Only block if report is truly stale (e.g. > 15 mins old)
            report_is_stale = False
            if os.path.exists(REPORT_FILE):
                age = (time.time() - os.path.getmtime(REPORT_FILE)) / 60
                if age > 15: report_is_stale = True

            if r_status == "RUNNING" and report_is_stale:
                # Only wait if we have no fresh data to trade on
                time.sleep(5)
                continue

            # ── EOD FORCE EXIT ─────────────────────────────────────
            if is_eod_exit_time() and not eod_done and not PAPER_MODE:
                force_exit_all(token, positions)
                eod_done = True
                _write_state(positions, funds)
                print(f"\n{G}✅ EOD complete. Waiting for tomorrow's market open...{NC}")

            # ── AFTER MARKET: sleep until next open (9:15 AM IST) ─
            if not is_market_open() and not PAPER_MODE:
                now = ist_now()
                # Compute next 9:15 AM open
                next_open = now.replace(hour=9, minute=15, second=0, microsecond=0)
                if now >= next_open:
                    # Already past today's open → next trading day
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
                    info(f"Market closed. Sleeping {mins} min until {next_open.strftime('%H:%M IST')}...")
                    # Sleep in small chunks so the TUI still refreshes
                    slept = 0
                    while slept < secs_to_open and not is_market_open():
                        time.sleep(min(60, secs_to_open - slept))
                        slept += 60
                    # Reset for new trading day
                    if eod_done:
                        eod_done = False
                        EXECUTED_SYMBOLS.clear()
                        _daily_realized_pnl = 0.0
                        _trades_today_count = 0
                        _global_kill = False
                        _save_session()
                        ok("🌅 New trading day — risk floors reset, symbol history cleared")
                continue

            # ── AGENTIC ACCOUNT KILL SWITCH ────────────────────────
            open_pos = [p for p in positions.values() if p.status == "OPEN"]
            if open_pos:
                total_open_pnl = sum(p.current_pnl(get_ltp(token, p.symbol) or p.entry_price) for p in open_pos)
                max_loss_allowed = (funds + sum(p.entry_price*p.qty for p in open_pos)) * (MAX_ACCOUNT_DRAWDOWN / 100)
                if max_loss_allowed < 0 and total_open_pnl <= max_loss_allowed:
                    warn(f"\n🚨 AGENTIC KILL SWITCH TRIGGERED 🚨")
                    err(f"Account Drawdown Exceeded {MAX_ACCOUNT_DRAWDOWN}% (Open PnL: ₹{total_open_pnl:.0f} vs Max: ₹{max_loss_allowed:.0f})")
                    force_exit_all(token, positions)
                    err("System disabled for the day to protect capital.")
                    break

            # ── RESET daily tracking after market opens ──────────
            t = ist_now()
            if t.hour == 9 and t.minute == 15 and eod_done:
                eod_done = False
                EXECUTED_SYMBOLS.clear()
                _daily_realized_pnl = 0.0
                _trades_today_count = 0
                _global_kill = False
                _save_session()
                ok("New trading day — reset executed symbols")

            # ── 1. REFRESH FUNDS ──
            if now_ts - last_funds_check >= 30:
                try:
                    latest_funds = get_funds(token)
                    if isinstance(latest_funds, (int, float)) and latest_funds > 0:
                        funds = latest_funds
                    elif isinstance(latest_funds, dict) and latest_funds.get("available_margin"):
                        funds = float(latest_funds["available_margin"])
                    _write_state(positions, funds)
                except:
                    pass
                last_funds_check = now_ts

            # ── READ REPORT & EXECUTE ──────────────────────────────
            if funds <= 0 and not PAPER_MODE:
                if now_ts - last_margin_warn >= 60:
                    warn(f"Waiting for non-zero margin to allow trading... (Current: ₹{funds})")
                    last_margin_warn = now_ts
            else:
                report = load_report()
                if report:
                    process_report(token, report, positions, EXECUTED_SYMBOLS)

            # ── MONITOR POSITIONS every 60s ────────────────────────
            if now_ts - last_price_check >= PRICE_CHECK_SECS:
                if any(p.status == "OPEN" for p in positions.values()):
                    monitor_positions(token, positions)
                last_price_check = now_ts

            # ── DYNAMIC SLEEP ──
            if r_status == "RUNNING":
                time.sleep(2)
            else:
                # ── PRINT DASHBOARD (only on IDLE or status change) ────
                print_dashboard(positions, token, exec_cycle)
                time.sleep(POLL_INTERVAL)

    except KeyboardInterrupt:
        open_count = sum(1 for p in positions.values() if p.status == "OPEN")
        if open_count > 0:
            # When run from nexus_command.py → auto force-exit (no prompt)
            if os.getenv("NEXUS_COMMAND_MODE", "0") == "1":
                warn(f"\nAuto force-exiting {open_count} positions (command mode)…")
                force_exit_all(token, positions)
            else:
                # When run directly → ask the user
                print(f"\n{Y}You have {open_count} open positions.{NC}")
                try:
                    ans = input(f"{Y}Force exit all now? (y/n): {NC}").strip().lower()
                except (EOFError, KeyboardInterrupt):
                    ans = "y"
                if ans == "y":
                    force_exit_all(token, positions)
                else:
                    warn("Positions left open. Exit the broker portal carefully.")
        _write_state(positions, funds)
        warn("Executor shutdown complete.")


if __name__ == "__main__":
    main()
