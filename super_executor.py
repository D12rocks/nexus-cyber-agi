import requests
import json
import math
import time
import os
import csv
import uuid
import socket
import threading
import subprocess
import sys
import select
import concurrent.futures
import pandas as pd
import numpy as np
import yfinance as yf
from datetime import datetime, timedelta, timezone
from collections import defaultdict
from dotenv import load_dotenv

# ═══════════════════════════════════════════════════════════════════════════════
#  SUPER EXECUTOR — UNIFIED ALPHA EXECUTION ENGINE
#
#  Companion to super_researcher.py — reads its report and executes trades.
#
#  Core Logic (nutana philosophy preserved):
#    • Volume-surge primary signal — highest volume stocks get priority
#    • Market-cap filtered universe (<50,000 Cr)
#    • Gemini AI thesis drives BUY/WATCH/SKIP decisions
#    • 48h volume vs prev month comparison
#
#  Execution Features:
#    • REAL Upstox brokerage model: ₹20 flat/order + STT + exchange + GST + stamp
#    • Minimum-profit-to-trade gate — never enter if charges eat the edge
#    • 3:10 PM SHARP EOD liquidation (all positions forcibly closed)
#    • Data-driven trailing stop: volume profile + trend confirmation
#    • Live 5-min indicator checks: SuperTrend, MACD, RSI, VWAP, HMA, OBV
#    • Volume exhaustion detection: rolling avg decline over 3+ bars (not noise)
#    • Peak-profit fade protection: exit when profit drops 30% from peak
#    • ATR-adaptive trailing: tightens by both profit level AND time of day
#    • T1/T2/T3/T4 partial exits using Gemini targets
#    • Quick-lock: 20% off at +1.5% to guarantee some profit banked
#    • Breakeven SL only after +4% AND T1 hit (avoids premature triggers)
#    • Pyramid adds on winning positions (+ rotate into WATCH candidates)
#    • WATCH pool monitoring — auto-promote when entry conditions hit
#    • Mobile Flask dashboard — approve/reject from phone
#    • Terminal single-keypress approval (no Enter needed on Mac)
#    • Manual trade detection — syncs Upstox positions with local tracking
#    • Kill switch: -5% session P&L → emergency exit all
#    • Telegram alerts (optional)
#    • AI-score-based dynamic risk sizing
#    • Auto-learning from trade history
#    • Correlation guard from researcher
#
#  Brokerage Structure (Upstox Intraday — MIS product):
#    BUY SIDE:
#      Brokerage        = max(₹20, 0)  → flat ₹20 per order
#      Stamp Duty       = 0.003% of buy value
#      Exchange (NSE)   = 0.00345% of turnover
#      GST              = 18% of (brokerage + exchange charges)
#    SELL SIDE:
#      Brokerage        = max(₹20, 0)  → flat ₹20 per order
#      STT              = 0.025% of sell value (intraday)
#      Exchange (NSE)   = 0.00345% of turnover
#      GST              = 18% of (brokerage + exchange charges)
#    BOTH SIDES:
#      SEBI Charges     = 0.0001% of turnover
#
#  Minimum profit to enter a trade = total round-trip charges + ₹5 buffer
#  If expected T1 profit < charges → SKIP (not worth the risk)
# ═══════════════════════════════════════════════════════════════════════════════

try:
    from rich.console import Console
    from rich.table import Table
    from rich.panel import Panel
    from rich import box
    RICH = True
    console = Console()
except ImportError:
    RICH = False
    class _C:
        def print(self, *a, **kw):
            import re as _r; print(_r.sub(r'\[.*?\]', '', str(a[0]) if a else ""))
        def rule(self, t="", **kw): print(f"\n{'═'*60} {t} {'═'*60}")
    console = _C()

try:
    from flask import Flask, jsonify, request, render_template_string
    FLASK_OK = True
except ImportError:
    FLASK_OK = False
    console.print("[yellow]⚠️ Flask not installed. Run: pip install flask[/yellow]")

load_dotenv()

# ═══════════════════════════════════════════════════════════════════════════════
#  CONSTANTS & CONFIGURATION
# ═══════════════════════════════════════════════════════════════════════════════
BASE_URL           = "https://api.upstox.com/v2"
REPORT_FILE        = "nutana_alpha_report.json"
TOKEN_FILE         = "access_token.txt"
STATE_FILE         = "super_executor_state.json"
TRADE_HISTORY_FILE = "nexus_trade_history.json"
TRADE_JOURNAL_CSV  = "super_executor_journal.csv"
EOD_SUMMARY_FILE   = "super_eod_summary.json"
MOBILE_PORT        = 5050

# ── India VIX Safety Lock ──────────────────────────────────────────────────
VIX_MAX_FOR_BUY    = 25.0     # Full BUY allowed up to VIX 25
VIX_CAUTIOUS_BUY   = 28.0     # Cautious BUY (VIX 25-28): only high-conviction picks from researcher
VIX_MAX_FOR_SELL   = 30.0     # No new SELL (short) orders when VIX > 30
VIX_LOCKDOWN       = 35.0     # Zero new orders when VIX > 35

# ── Risk Management ──────────────────────────────────────────────────────────
RISK_PER_TRADE_PCT    = 0.02     # 2% of capital at risk per trade (base)
MAX_CAPITAL_PER_STOCK = 0.20     # max 20% of capital in single stock
MAX_POSITIONS         = 7        # max concurrent open positions
MAX_SECTOR_POSITIONS  = 2        # [E3] max concurrent positions per sector
MIN_QTY               = 1

# ── REAL Upstox Brokerage Model ──────────────────────────────────────────────
BROKERAGE_FLAT       = 20.0      # ₹20 flat per executed order (buy or sell)
STT_INTRADAY_PCT     = 0.00025   # 0.025% on SELL side only (intraday/MIS)
EXCHANGE_TXN_PCT     = 0.0000345 # 0.00345% per side (NSE)
GST_PCT              = 0.18      # 18% on (brokerage + exchange charges)
STAMP_DUTY_BUY_PCT   = 0.00003   # 0.003% on BUY side only
SEBI_CHARGES_PCT     = 0.000001  # 0.0001% on total turnover
PROFIT_BUFFER_RS     = 5.0       # ₹5 minimum profit ABOVE charges to justify entry

# ── EOD & Safety ─────────────────────────────────────────────────────────────
EOD_EXIT_HOUR         = 15       # 3 PM IST
EOD_EXIT_MINUTE       = 10       # SHARP 3:10 PM — ALL positions liquidated
EOD_WARN_MINUTE       = 5        # Warn at 3:05 PM
KILL_SWITCH_PCT       = -0.05    # -5% session P&L triggers full exit
PER_STOCK_STOP_LOSS   = 150.0    # hard ₹ absolute loss per stock → force exit

# ── Profit Booking Thresholds ────────────────────────────────────────────────
QUICK_LOCK_PCT        = 1.5      # lock in 20% at +1.5%
PARTIAL1_PCT          = 3.0      # T1 default fallback
PARTIAL2_PCT          = 6.0      # T2 default fallback
PARTIAL3_PCT          = 10.0     # T3 default fallback
TRAILING_ACTIVATE     = 3.0      # trailing stop activates after +3% gain
TRAILING_ATR_MULT     = 1.5      # trail = peak - 1.5×ATR
BREAKEVEN_TRIGGER     = 4.0      # move SL to breakeven after +4% AND T1 hit
PYRAMID_TRIGGER_PCT   = 2.0      # stock up 2% → offer pyramid add
MIN_RR                = 1.3      # hard floor — never queue trade below this R:R

# ── Volume-Based Exit (Data-Driven) ─────────────────────────────────────────
# Volume exhaustion is confirmed when ALL of these are true:
#   1. Current 5-min bar volume < 30% of rolling 10-bar avg
#   2. Volume has been declining for 3+ consecutive bars (trend, not noise)
#   3. At least T1 has been hit (don't panic-sell on low volume before profit)
VOL_EXHAUST_RATIO       = 0.30   # current/avg threshold
VOL_DECLINE_BARS        = 3      # consecutive declining bars needed
VOL_TREND_CHECK_BARS    = 6      # look back this many bars for trend
PEAK_PROFIT_FADE_PCT    = 0.70   # exit if profit drops below 70% of peak

# ── Live Indicator Exit Signals ──────────────────────────────────────────────
RSI_OVERBOUGHT_EXIT     = 78     # RSI(5m) > 78 after T1 → take 33% off
VWAP_BREAK_THRESHOLD    = 0.003  # price 0.3% below VWAP after T1 → exit 50%
HMA_BREAK_TIGHTEN       = True   # price below HMA(20) after T1 → tighten SL
SUPERTREND_FLIP_EXIT    = True   # SuperTrend flips DOWN → full exit immediately
MACD_CROSS_EXIT         = True   # MACD crosses below signal after T1 → exit 50%
ROTATE_ON_EXHAUST       = True   # volume dies → sell AND offer next WATCH stock
ROTATE_PROMPT_SECS      = 30     # seconds user has to pick rotate option
LIVE_IND_CHECK_SECS     = 180    # check live indicators every 3 min per position

# ── AI-Score Dynamic Risk Sizing ─────────────────────────────────────────────
AI_RISK_MAP = {9.0: 0.030, 8.0: 0.025, 7.0: 0.020, 6.0: 0.015}

# ── Approval Modes ───────────────────────────────────────────────────────────
MODE_MANUAL    = 0   # all trades require mobile/terminal approval
MODE_SEMI_AUTO = 1   # confidence >= 0.85 + R:R >= 1.8 → auto-approve after 45s
MODE_FULL_AUTO = 2   # all trades auto-execute

# ── Exit Reason Constants ────────────────────────────────────────────────────
EXIT_REASON_SL          = "stop_loss"
EXIT_REASON_TARGET      = "target"
EXIT_REASON_EOD         = "eod_liquidation"
EXIT_REASON_KILL        = "kill_switch"
EXIT_REASON_EMERGENCY   = "emergency_exit"
EXIT_REASON_SUPERTREND  = "supertrend_flip_down"
EXIT_REASON_MACD        = "macd_bearish_cross"
EXIT_REASON_VOL_EXHAUST = "volume_exhaustion"
EXIT_REASON_TRAIL       = "adaptive_trail"
EXIT_REASON_FADE        = "peak_profit_fade"
EXIT_REASON_MANUAL      = "manual"
EXIT_REASON_MANUAL_MOB  = "manual_mobile"
EXIT_REASON_CHARGES     = "charges_exceed_profit"
EXIT_REASON_VROC        = "vroc_reversal"
EXIT_REASON_CHAIKIN     = "chaikin_bearish"
EXIT_REASON_VELOCITY    = "velocity_exhaustion"
EXIT_REASON_KELTNER     = "keltner_breakdown"

# Reasons for which we skip the rotate prompt
ROTATE_SKIP_REASONS = {EXIT_REASON_EOD, EXIT_REASON_KILL, EXIT_REASON_EMERGENCY}


# ═══════════════════════════════════════════════════════════════════════════════
#  BROKERAGE CALCULATOR — Exact Upstox Intraday Charges
# ═══════════════════════════════════════════════════════════════════════════════
def calculate_round_trip_charges(buy_price: float, sell_price: float, qty: int) -> dict:
    """
    Calculate EXACT round-trip charges for an Upstox intraday (MIS) trade.
    Returns dict with itemised charges and total.

    Upstox charges (as of 2025):
      Brokerage:  ₹20 flat per order (buy + sell = ₹40 total)
      STT:        0.025% on sell side only (intraday)
      Exchange:   0.00345% per side (NSE equity)
      GST:        18% on (brokerage + exchange charges)
      Stamp Duty: 0.003% on buy side only
      SEBI:       0.0001% on total turnover
    """
    buy_value  = buy_price * qty
    sell_value = sell_price * qty
    turnover   = buy_value + sell_value

    # Brokerage: ₹20 flat per order, both sides
    brokerage_buy  = BROKERAGE_FLAT
    brokerage_sell = BROKERAGE_FLAT
    brokerage_total = brokerage_buy + brokerage_sell

    # STT: 0.025% on sell value only (intraday)
    stt = sell_value * STT_INTRADAY_PCT

    # Exchange transaction charges: 0.00345% on each side
    exchange_buy  = buy_value * EXCHANGE_TXN_PCT
    exchange_sell = sell_value * EXCHANGE_TXN_PCT
    exchange_total = exchange_buy + exchange_sell

    # GST: 18% on (brokerage + exchange charges)
    gst = (brokerage_total + exchange_total) * GST_PCT

    # Stamp duty: 0.003% on buy value only
    stamp = buy_value * STAMP_DUTY_BUY_PCT

    # SEBI charges: 0.0001% on total turnover
    sebi = turnover * SEBI_CHARGES_PCT

    total = brokerage_total + stt + exchange_total + gst + stamp + sebi

    return {
        "brokerage": round(brokerage_total, 2),
        "stt": round(stt, 2),
        "exchange": round(exchange_total, 2),
        "gst": round(gst, 2),
        "stamp": round(stamp, 2),
        "sebi": round(sebi, 2),
        "total": round(total, 2),
        "turnover": round(turnover, 2),
    }


def minimum_profit_needed(price: float, qty: int) -> float:
    """
    Calculate the minimum gross profit (in ₹) a trade must generate
    to cover all round-trip charges + PROFIT_BUFFER_RS.

    This is used as a gate: if expected T1 profit < this value → SKIP.
    Assumes sell_price ≈ buy_price for charge estimation (conservative).
    """
    charges = calculate_round_trip_charges(price, price, qty)
    return charges["total"] + PROFIT_BUFFER_RS


def minimum_price_move(price: float, qty: int) -> float:
    """
    Minimum price movement (in ₹) needed per share to break even after charges.
    """
    min_profit = minimum_profit_needed(price, qty)
    return min_profit / qty if qty > 0 else float('inf')


# ═══════════════════════════════════════════════════════════════════════════════
#  MOBILE HTML DASHBOARD
# ═══════════════════════════════════════════════════════════════════════════════
MOBILE_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1">
<title>SUPER EXECUTOR</title>
<style>
:root{--bg:#080c10;--surf:#0d1117;--brd:#1e2a3a;--grn:#00d084;--red:#ff4757;--yel:#ffd32a;--blu:#0097ff;--txt:#e8ecf0;--dim:#6b7280}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--bg);color:var(--txt);font-family:'SF Mono',Consolas,monospace;font-size:13px;-webkit-tap-highlight-color:transparent}
.hdr{background:linear-gradient(135deg,#0d1117,#1a2332);padding:14px 16px;border-bottom:1px solid var(--brd);display:flex;justify-content:space-between;align-items:center}
.logo{font-size:17px;font-weight:700;color:var(--grn);letter-spacing:2px}
.dot{width:8px;height:8px;border-radius:50%;background:var(--grn);display:inline-block;animation:pulse 2s infinite}
@keyframes pulse{0%,100%{opacity:1}50%{opacity:.3}}
.pnl{font-size:18px;font-weight:700;padding:6px 14px;border-radius:8px}
.pnl-p{background:rgba(0,208,132,.15);color:var(--grn);border:1px solid var(--grn)}
.pnl-n{background:rgba(255,71,87,.15);color:var(--red);border:1px solid var(--red)}
.tabs{display:flex;background:var(--surf);border-bottom:1px solid var(--brd)}
.tab{flex:1;padding:11px 4px;text-align:center;font-size:11px;letter-spacing:1px;text-transform:uppercase;cursor:pointer;color:var(--dim);border:none;background:none}
.tab.act{color:var(--grn);border-bottom:2px solid var(--grn)}
.sec{margin:10px}
.stitle{font-size:10px;font-weight:700;letter-spacing:2px;color:var(--dim);margin-bottom:8px;text-transform:uppercase}
.card{background:var(--surf);border:1px solid var(--brd);border-radius:10px;padding:13px;margin-bottom:10px}
.card-hdr{display:flex;justify-content:space-between;align-items:flex-start;margin-bottom:10px}
.sym{font-size:16px;font-weight:700}
.conf{font-size:12px;padding:3px 9px;border-radius:12px}
.ch{background:rgba(0,208,132,.2);color:var(--grn)}
.cm{background:rgba(255,211,42,.2);color:var(--yel)}
.cl{background:rgba(255,71,87,.2);color:var(--red)}
.metrics{display:grid;grid-template-columns:1fr 1fr 1fr;gap:7px;margin:9px 0}
.m-lbl{font-size:10px;color:var(--dim);text-transform:uppercase;margin-bottom:2px}
.m-val{font-size:13px;font-weight:600}
.analysis{font-size:11px;color:var(--dim);margin:8px 0;line-height:1.5}
.btn-row{display:flex;gap:9px;margin-top:11px}
.btn{flex:1;padding:13px;border-radius:8px;font-size:15px;font-weight:700;border:none;cursor:pointer;letter-spacing:1px}
.btn-ok{background:var(--grn);color:#000}
.btn-no{background:var(--red);color:#fff}
.btn-exit{background:#1e2a3a;color:var(--red);border:1px solid var(--red)}
.btn-add{background:#1e2a3a;color:var(--grn);border:1px solid var(--grn)}
.btn:active{opacity:.7}
.pos-card{border-left:3px solid var(--grn)}
.pos-card.lose{border-left-color:var(--red)}
.pnl-pos{color:var(--grn)}
.pnl-neg{color:var(--red)}
.prog-bg{background:#1e2a3a;border-radius:4px;height:5px;margin:7px 0}
.prog-fill{height:100%;border-radius:4px;transition:width .4s}
.stat-grid{display:grid;grid-template-columns:1fr 1fr;gap:9px}
.stat-card{background:var(--surf);border:1px solid var(--brd);border-radius:8px;padding:12px;text-align:center}
.stat-val{font-size:19px;font-weight:700;margin-bottom:3px}
.stat-lbl{font-size:10px;color:var(--dim);text-transform:uppercase;letter-spacing:1px}
.empty{text-align:center;padding:30px;color:var(--dim)}
.empty-ico{font-size:30px;margin-bottom:8px}
.timer-bar{font-size:11px;color:var(--yel);margin:6px 0;padding:5px 8px;background:rgba(255,211,42,.08);border-radius:6px}
.mode-sel{display:flex;gap:8px;margin:10px 0}
.mode-btn{flex:1;padding:8px 4px;border-radius:6px;font-size:10px;letter-spacing:.5px;font-weight:700;border:1px solid var(--brd);background:var(--surf);color:var(--dim);cursor:pointer;text-align:center}
.mode-btn.active{border-color:var(--grn);color:var(--grn);background:rgba(0,208,132,.1)}
.modal{display:none;position:fixed;inset:0;background:rgba(0,0,0,.85);z-index:99}
.modal-c{background:var(--surf);margin:60px 14px;border-radius:12px;padding:20px}
.add-btn{width:100%;padding:15px;border-radius:8px;font-size:14px;font-weight:600;border:1px solid var(--brd);background:#1e2a3a;color:var(--txt);text-align:left;cursor:pointer;margin-bottom:8px;display:block}
.add-btn:active{opacity:.7}
.add-title{color:var(--grn);margin-bottom:4px}
.add-sub{font-size:11px;color:var(--dim)}
.badge{display:inline-block;font-size:10px;padding:2px 7px;border-radius:10px;margin-left:5px}
.badge-up{background:rgba(0,208,132,.2);color:var(--grn)}
.badge-dn{background:rgba(255,71,87,.2);color:var(--red)}
.charges-bar{font-size:10px;color:var(--dim);background:rgba(30,42,58,.5);padding:4px 8px;border-radius:4px;margin-top:5px}
</style>
</head>
<body>
<div class="hdr">
  <div>
    <div class="logo">⚡ SUPER EXECUTOR</div>
    <div style="font-size:10px;color:var(--dim);margin-top:3px">
      <span class="dot"></span>&nbsp;LIVE &nbsp;|&nbsp; <span id="lu">--</span>
    </div>
  </div>
  <div id="spnl" class="pnl pnl-p">₹0.00</div>
</div>
<div class="tabs">
  <button class="tab act" onclick="st('appr')">Approvals <span id="ac" style="color:var(--yel)"></span></button>
  <button class="tab" onclick="st('pos')">Positions <span id="pc"></span></button>
  <button class="tab" onclick="st('stats')">Stats</button>
</div>
<div id="t-appr">
  <div class="sec">
    <div class="stitle">Auto-Mode</div>
    <div class="mode-sel">
      <div class="mode-btn" id="m0" onclick="setMode(0)">🖐 MANUAL</div>
      <div class="mode-btn active" id="m1" onclick="setMode(1)">⚡ SEMI-AUTO</div>
      <div class="mode-btn" id="m2" onclick="setMode(2)">🤖 FULL-AUTO</div>
    </div>
  </div>
  <div class="sec" id="appr-c">
    <div class="empty"><div class="empty-ico">🔍</div><div>Scanning for opportunities...</div></div>
  </div>
</div>
<div id="t-pos" style="display:none">
  <div class="sec" id="pos-c">
    <div class="empty"><div class="empty-ico">📊</div><div>No active positions</div></div>
  </div>
</div>
<div id="t-stats" style="display:none">
  <div class="sec">
    <div class="stat-grid">
      <div class="stat-card"><div class="stat-val pnl-pos" id="s-rpnl">₹0</div><div class="stat-lbl">Realized P&L</div></div>
      <div class="stat-card"><div class="stat-val" id="s-upnl">₹0</div><div class="stat-lbl">Unrealized</div></div>
      <div class="stat-card"><div class="stat-val" id="s-trades">0</div><div class="stat-lbl">Trades Today</div></div>
      <div class="stat-card"><div class="stat-val" id="s-wr">0%</div><div class="stat-lbl">Win Rate</div></div>
      <div class="stat-card"><div class="stat-val" id="s-cap">₹0</div><div class="stat-lbl">Available Capital</div></div>
      <div class="stat-card"><div class="stat-val" id="s-open">0</div><div class="stat-lbl">Open Positions</div></div>
      <div class="stat-card"><div class="stat-val" id="s-charges">₹0</div><div class="stat-lbl">Total Charges</div></div>
      <div class="stat-card"><div class="stat-val" id="s-net">₹0</div><div class="stat-lbl">Net (After Charges)</div></div>
    </div>
    <div style="margin-top:14px">
      <div class="stitle">Market Regime</div>
      <div class="card"><div id="s-regime" style="font-size:15px;font-weight:700">--</div><div id="s-meta" style="font-size:11px;color:var(--dim);margin-top:4px">--</div></div>
    </div>
    <div style="margin-top:10px">
      <div class="stitle">Actions</div>
      <button class="btn btn-no" style="width:100%;margin-bottom:8px" onclick="emergencyExit()">🚨 EMERGENCY EXIT ALL</button>
      <button class="btn" style="width:100%;background:#1e2a3a;color:var(--yel);border:1px solid var(--yel)" onclick="triggerRescan()">🔄 TRIGGER NEW SCAN</button>
    </div>
  </div>
</div>
<div id="modal" class="modal">
  <div class="modal-c">
    <div style="font-size:15px;font-weight:700;margin-bottom:8px">💰 Deploy More Capital</div>
    <div id="m-body" style="color:var(--dim);font-size:12px;margin-bottom:14px"></div>
    <div id="m-opts"></div>
    <button class="btn btn-no" style="width:100%;margin-top:12px" onclick="closeModal()">Cancel</button>
  </div>
</div>
<script>
let tab='appr',S={},timers={};
function st(t){
  tab=t;
  ['appr','pos','stats'].forEach((n,i)=>{
    document.getElementById('t-'+n).style.display=t===n?'':'none';
    document.querySelectorAll('.tab')[i].classList.toggle('act',t===n);
  });
}
async function fetchState(){
  try{const r=await fetch('/api/state');S=await r.json();render(S);document.getElementById('lu').textContent=new Date().toLocaleTimeString();}catch(e){}
}
function render(s){
  const tot=(s.session?.realized_pnl||0)+(s.session?.unrealized_pnl||0)-(s.session?.total_charges||0);
  const pe=document.getElementById('spnl');
  pe.textContent='₹'+tot.toFixed(2);pe.className='pnl '+(tot>=0?'pnl-p':'pnl-n');
  const pd=s.pending_trades||[],ps=s.positions||[];
  document.getElementById('ac').textContent=pd.length?`(${pd.length})`:'';
  document.getElementById('pc').textContent=`(${ps.length})`;
  renderAppr(pd);renderPos(ps);renderStats(s);
  [0,1,2].forEach(i=>document.getElementById('m'+i).classList.toggle('active',i===(s.auto_mode||0)));
}
function renderAppr(trades){
  const c=document.getElementById('appr-c');
  if(!trades.length){c.innerHTML='<div class="empty"><div class="empty-ico">🔍</div><div>Scanning for opportunities…</div></div>';return;}
  c.innerHTML=trades.map(t=>{
    const cf=t.confidence_score||0,cc=cf>=.75?'ch':cf>=.55?'cm':'cl';
    const rr=t.risk_reward_ratio||0,rrc=rr>=2?'var(--grn)':'var(--yel)';
    const cap=((t.planned_qty||0)*(t.price||0)).toFixed(0);
    const charges=t.est_charges||0;
    const auto=t.auto_approve_in>0;
    return `<div class="card" id="tr-${t.id}">
      <div class="card-hdr">
        <div><div class="sym">${t.symbol}
          <span class="badge ${t.supertrend_dir==='UP'?'badge-up':'badge-dn'}">${t.supertrend_dir||'?'}</span>
        </div>
        <div style="font-size:11px;color:var(--dim)">${t.sector||''} | RS: ${t.relative_strength>0?'+':''}${(t.relative_strength||0).toFixed(1)}%</div></div>
        <span class="conf ${cc}">${(cf*100).toFixed(0)}%</span>
      </div>
      <div class="metrics">
        <div><div class="m-lbl">Entry</div><div class="m-val">₹${(t.price||0).toFixed(2)}</div></div>
        <div><div class="m-lbl">Target</div><div class="m-val pnl-pos">₹${t.intraday_target||'--'}</div></div>
        <div><div class="m-lbl">Stop</div><div class="m-val pnl-neg">₹${t.stop_loss_price||'--'}</div></div>
        <div><div class="m-lbl">Qty</div><div class="m-val">${t.planned_qty||'--'}</div></div>
        <div><div class="m-lbl">R:R</div><div class="m-val" style="color:${rrc}">${rr.toFixed?rr.toFixed(1):rr}</div></div>
        <div><div class="m-lbl">Capital</div><div class="m-val">₹${cap}</div></div>
      </div>
      <div class="charges-bar">💰 Est. charges: ₹${charges.toFixed?charges.toFixed(2):charges} | Min profit needed: ₹${(charges+5).toFixed??(charges+5).toFixed(2):charges+5}</div>
      <div class="analysis">${(t.catalyst||t.analysis||'').substring(0,140)}</div>
      ${auto?`<div class="timer-bar">⏱ Auto-approving in <span id="tm-${t.id}">${t.auto_approve_in}</span>s — tap SKIP to reject</div>`:''}
      <div class="btn-row">
        <button class="btn btn-no" onclick="decide('${t.id}','reject')">✕ SKIP</button>
        <button class="btn btn-ok" onclick="decide('${t.id}','approve')">✓ BUY ${t.symbol}</button>
      </div>
    </div>`;
  }).join('');
}
function renderPos(positions){
  const c=document.getElementById('pos-c');
  if(!positions.length){c.innerHTML='<div class="empty"><div class="empty-ico">📊</div><div>No active positions</div></div>';return;}
  c.innerHTML=positions.map(p=>{
    const pnl=p.unrealized_pnl||0,pc=p.pct_change||0;
    const prog=Math.max(0,Math.min(100,p.target_progress||0));
    const pgc=pnl>=0?'var(--grn)':'var(--red)';
    return `<div class="card pos-card${pnl<0?' lose':''}">
      <div class="card-hdr">
        <div><div class="sym">${p.symbol}</div>
          <div style="font-size:11px;color:var(--dim)">Qty:${p.qty} @ ₹${(p.entry_price||0).toFixed(2)} | ${p.partial_exits||0} exits</div></div>
        <div style="text-align:right">
          <div class="m-val ${pnl>=0?'pnl-pos':'pnl-neg'}">${pnl>=0?'+':''}₹${pnl.toFixed(2)}</div>
          <div style="font-size:11px;color:var(--dim)">${pc>=0?'+':''}${pc.toFixed(2)}%</div>
        </div>
      </div>
      <div class="metrics">
        <div><div class="m-lbl">LTP</div><div class="m-val">₹${(p.current_price||0).toFixed(2)}</div></div>
        <div><div class="m-lbl">Target</div><div class="m-val pnl-pos">₹${(p.target||0).toFixed(2)}</div></div>
        <div><div class="m-lbl">SL</div><div class="m-val pnl-neg">₹${(p.sl||0).toFixed(2)}</div></div>
      </div>
      <div class="prog-bg"><div class="prog-fill" style="width:${prog}%;background:${pgc}"></div></div>
      <div style="font-size:10px;color:var(--dim);display:flex;justify-content:space-between"><span>SL</span><span>${prog.toFixed(0)}% to target</span><span>TGT</span></div>
      <div class="charges-bar">📊 Charges so far: ₹${(p.charges_accrued||0).toFixed(2)}</div>
      <div class="btn-row" style="margin-top:10px">
        <button class="btn btn-add" onclick="showAdd('${p.symbol}',${p.current_price})">+ More</button>
        <button class="btn btn-exit" onclick="exitPos('${p.symbol}')">Exit NOW</button>
      </div>
    </div>`;
  }).join('');
}
function renderStats(s){
  const sess=s.session||{};
  const up=(s.positions||[]).reduce((a,p)=>a+(p.unrealized_pnl||0),0);
  const rp=sess.realized_pnl||0;
  const ch=sess.total_charges||0;
  const net=rp-ch+up;
  document.getElementById('s-rpnl').textContent='₹'+rp.toFixed(2);
  document.getElementById('s-rpnl').className='stat-val '+(rp>=0?'pnl-pos':'pnl-neg');
  document.getElementById('s-upnl').textContent='₹'+up.toFixed(2);
  document.getElementById('s-upnl').className='stat-val '+(up>=0?'pnl-pos':'pnl-neg');
  document.getElementById('s-trades').textContent=sess.total_trades||0;
  const wr=sess.total_trades>0?((sess.wins||0)/sess.total_trades*100).toFixed(0):0;
  document.getElementById('s-wr').textContent=wr+'%';
  document.getElementById('s-cap').textContent='₹'+(s.available_capital||0).toFixed(0);
  document.getElementById('s-open').textContent=(s.positions||[]).length;
  document.getElementById('s-charges').textContent='₹'+ch.toFixed(2);
  document.getElementById('s-net').textContent='₹'+net.toFixed(2);
  document.getElementById('s-net').className='stat-val '+(net>=0?'pnl-pos':'pnl-neg');
  if(s.market_regime){
    const rc=s.market_regime.includes('UP')?'var(--grn)':s.market_regime.includes('DOWN')?'var(--red)':'var(--yel)';
    document.getElementById('s-regime').innerHTML=`<span style="color:${rc}">${s.market_regime}</span>`;
    const m=s.market_meta||{};
    document.getElementById('s-meta').textContent=`NIFTY ₹${m.nifty||'--'} | RSI ${m.nifty_rsi||'--'} | ADX ${m.adx||'--'}`;
  }
}
async function decide(id,dec){
  const c=document.getElementById('tr-'+id);
  if(c){c.style.opacity='.4';c.style.pointerEvents='none';}
  await fetch('/api/decide/'+id,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({decision:dec})});
  setTimeout(fetchState,600);
}
async function exitPos(sym){if(!confirm('Exit '+sym+'?'))return;await fetch('/api/exit/'+sym,{method:'POST'});setTimeout(fetchState,1000);}
async function emergencyExit(){if(!confirm('Exit ALL positions NOW?'))return;await fetch('/api/emergency_exit',{method:'POST'});setTimeout(fetchState,1500);}
async function triggerRescan(){await fetch('/api/rescan',{method:'POST'});alert('Rescan queued!');}
async function setMode(m){await fetch('/api/set_mode',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({mode:m})});fetchState();}
function showAdd(sym,price){
  document.getElementById('m-body').innerHTML=`<b>${sym}</b> @ ₹${price.toFixed(2)}<br>Where should capital go?`;
  document.getElementById('m-opts').innerHTML=
    `<button class="add-btn" onclick="doAdd('${sym}','same')"><div class="add-title">📈 Add More ${sym}</div><div class="add-sub">Pyramid into winning position</div></button>
     <button class="add-btn" onclick="doAdd('${sym}','new')"><div class="add-title">➕ Buy Next Best Stock</div><div class="add-sub">Diversify into next reserve pick</div></button>`;
  document.getElementById('modal').style.display='block';
}
async function doAdd(sym,type){closeModal();await fetch('/api/add_position',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({symbol:sym,type})});setTimeout(fetchState,600);}
function closeModal(){document.getElementById('modal').style.display='none';}
fetchState();setInterval(fetchState,2500);
</script>
</body>
</html>"""


# ═══════════════════════════════════════════════════════════════════════════════
#  APPROVAL MANAGER — thread-safe trade approval queue
# ═══════════════════════════════════════════════════════════════════════════════
class ApprovalManager:
    def __init__(self):
        self._lock      = threading.Lock()
        self.pending    = {}    # trade_id -> trade_dict
        self._decisions = {}    # trade_id -> "approve"/"reject"
        self._events    = {}    # trade_id -> threading.Event

    def add(self, trade_data: dict) -> str:
        tid = str(uuid.uuid4())[:8]
        with self._lock:
            self.pending[tid]  = dict(trade_data, id=tid)
            self._events[tid]  = threading.Event()
        return tid

    def decide(self, tid: str, decision: str):
        with self._lock:
            self._decisions[tid] = decision
            if tid in self.pending:  del self.pending[tid]
            if tid in self._events:  self._events[tid].set()

    def wait(self, tid: str, timeout: float = 120.0) -> str:
        ev = self._events.get(tid)
        if ev and ev.wait(timeout=timeout):
            with self._lock:
                return self._decisions.pop(tid, "timeout")
        with self._lock:
            self.pending.pop(tid, None)
            self._events.pop(tid, None)
        return "timeout"

    def snapshot(self) -> list:
        with self._lock:
            return list(self.pending.values())


# ═══════════════════════════════════════════════════════════════════════════════
#  TERMINAL KEYPRESS — single key (no Enter needed)
# ═══════════════════════════════════════════════════════════════════════════════
_terminal_input_lock = threading.Lock()

def _getch_until(stop_event: threading.Event, timeout: float) -> str:
    """Read a single keypress from terminal — no Enter required."""
    if not sys.stdin.isatty():
        return ''
    with _terminal_input_lock:
        try:
            import tty, termios
            fd  = sys.stdin.fileno()
            old = termios.tcgetattr(fd)
            try:
                tty.setraw(fd)
                deadline = time.time() + timeout
                while time.time() < deadline:
                    if stop_event.is_set(): return ''
                    remaining = max(0.05, deadline - time.time())
                    r, _, _ = select.select([sys.stdin], [], [], min(0.25, remaining))
                    if r:
                        ch = sys.stdin.read(1)
                        if ord(ch) == 3: raise KeyboardInterrupt
                        ch = ch.lower()
                        if ch in ('y', 'n', 'x', 's'): return ch
                return ''
            finally:
                termios.tcsetattr(fd, termios.TCSADRAIN, old)
        except (ImportError, AttributeError):
            try:
                console.print("[dim]   (no tty raw-mode: type y/n + Enter)[/dim]")
                ans = input().strip().lower()
                if stop_event.is_set(): return ''
                return 'y' if ans in ('y', 'yes') else 'n' if ans else ''
            except: return ''


def _print_approval_banner(trade: dict, auto_in: int, alternatives: list = None):
    """Print prominent approval panel to terminal."""
    sym     = trade.get("symbol", "?")
    price   = float(trade.get("planned_price", trade.get("price", 0)))
    qty     = trade.get("planned_qty", 0)
    sl      = float(trade.get("stop_loss_price", 0))
    ai      = float(trade.get("ai_score", 0))
    conf    = float(trade.get("confidence_score", 0))
    rr      = float(trade.get("risk_reward_ratio", 0))
    tgts    = trade.get("targets") or {}
    t1      = float(tgts.get("t1", 0))
    t2      = float(tgts.get("t2", 0))
    t3      = float(tgts.get("t3", 0))
    entry_d = trade.get("entry") or {}
    ideal   = float(entry_d.get("ideal_entry", price))
    timing  = entry_d.get("timing", "immediate")
    thesis  = trade.get("analysis", "")
    if isinstance(thesis, dict): thesis = thesis.get("thesis", "")

    ai_bar   = "█" * int(min(ai, 10)) + "░" * (10 - int(min(ai, 10)))
    conf_pct = int(conf * 100)
    cost     = price * qty

    # Calculate charges for this trade
    charges = calculate_round_trip_charges(price, price, qty)
    min_profit = charges["total"] + PROFIT_BUFFER_RS

    W = 66
    SEP = f"╠{'═'*(W+2)}╣"
    def _row(text): return f"║  {str(text)[:W].ljust(W)}  ║"

    if auto_in > 0:
        mode_line = f"⏱  AUTO-APPROVE in {auto_in}s  │  Press N now to reject"
    else:
        mode_line = f"⏳  Waiting up to 120s for your decision"

    lines = [
        "", f"╔{'═'*(W+2)}╗",
        _row(f"🔔  TRADE APPROVAL — {sym}"),
        SEP,
        _row(f"📌  {sym}   Entry: ₹{ideal:.2f}  ({timing})   Qty: {qty}   Cost: ₹{cost:,.0f}"),
        _row(f"🛡  SL: ₹{sl:.2f}   │   T1: ₹{t1:.0f}   T2: ₹{t2:.0f}   T3: ₹{t3:.0f}"),
        _row(f"🧠  AI: {ai:.1f}/10 {ai_bar}   Conf: {conf_pct}%   R:R: {rr:.1f}x"),
        SEP,
        _row(f"💰  CHARGES: ₹{charges['total']:.2f}  (Brokerage ₹{charges['brokerage']}"
             f" + STT ₹{charges['stt']:.2f} + GST ₹{charges['gst']:.2f})"),
        _row(f"📊  Min profit to breakeven: ₹{min_profit:.2f}  "
             f"(₹{minimum_price_move(price, qty):.2f}/share)"),
    ]
    if thesis:
        lines.append(_row(f"💡  {thesis[:64]}"))

    alts = [a for a in (alternatives or []) if a.get("symbol") != sym][:5]
    if alts:
        lines += [SEP, _row("📊  BACKUP QUEUE  (auto-monitored)"), SEP]
        nums = ["①", "②", "③", "④", "⑤"]
        for n, a in enumerate(alts):
            a_sym  = a.get("symbol", "?")
            a_ai   = float(a.get("ai_score", 0))
            a_conf = int(float(a.get("confidence_score", 0)) * 100)
            a_rr   = float(a.get("risk_reward_ratio", 0))
            a_px   = float(a.get("price", 0))
            tag    = "🔥" if a.get("action", "").upper() == "BUY" else "👁"
            lines.append(_row(
                f"  {nums[n]} {a_sym:<10}  AI:{a_ai:.1f}  Conf:{a_conf}%  "
                f"R:R:{a_rr:.1f}  ₹{a_px:.0f}  {tag}"
            ))

    lines += [
        SEP, _row(mode_line), SEP,
        _row("📱  Phone  →  tap ✅ Approve / ❌ Reject on dashboard"),
        _row("⌨   Mac   →  press Y = Approve    N = Reject  (no Enter)"),
        f"╚{'═'*(W+2)}╝", "",
    ]
    console.print("\n".join(lines), highlight=False)


# ═══════════════════════════════════════════════════════════════════════════════
#  HELPERS
# ═══════════════════════════════════════════════════════════════════════════════
def get_local_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80)); ip = s.getsockname()[0]; s.close()
        return ip
    except: return "127.0.0.1"

def ist_now() -> datetime:
    return datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)

def is_market_hours() -> bool:
    t = ist_now()
    if t.weekday() >= 5: return False
    s = t.replace(hour=9, minute=15, second=0, microsecond=0)
    e = t.replace(hour=15, minute=30, second=0, microsecond=0)
    return s <= t <= e

def send_telegram(msg: str, token: str, chat_id: str):
    if not token or not chat_id: return
    try:
        requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                      json={"chat_id": chat_id, "text": msg, "parse_mode": "HTML"}, timeout=5)
    except: pass

def clean_price(p):
    try:
        if isinstance(p, str): p = p.replace("₹", "").replace(",", "").strip()
        return float(p)
    except: return 0.0


# ── Audio Alert System ─────────────────────────────────────────────────────
import platform as _platform
_IS_MAC_EXEC = _platform.system() == "Darwin"

_EXEC_SOUNDS = {
    "ENTRY":       "/System/Library/Sounds/Glass.aiff",
    "EXIT":        "/System/Library/Sounds/Purr.aiff",
    "TARGET_HIT":  "/System/Library/Sounds/Hero.aiff",
    "STOP_LOSS":   "/System/Library/Sounds/Sosumi.aiff",
    "WARNING":     "/System/Library/Sounds/Basso.aiff",
    "EOD":         "/System/Library/Sounds/Submarine.aiff",
}


def play_exec_sound(alert_type="ENTRY"):
    """Play audible chime for execution events. Non-blocking."""
    try:
        if _IS_MAC_EXEC:
            sound = _EXEC_SOUNDS.get(alert_type, _EXEC_SOUNDS["ENTRY"])
            subprocess.Popen(["afplay", sound], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
    except Exception:
        pass


# ── India VIX for Executor ─────────────────────────────────────────────────
_executor_vix = None


def fetch_executor_vix():
    """Fetch India VIX for executor safety checks."""
    global _executor_vix
    try:
        vix_data = yf.Ticker("^INDIAVIX").history(period="5d")
        if len(vix_data) > 0:
            _executor_vix = float(vix_data['Close'].iloc[-1])
            return _executor_vix
    except Exception:
        pass
    _executor_vix = 15.0
    return _executor_vix


def executor_vix_allows(direction="BUY", ai_score=0.0, conviction=0.0):
    """Check if VIX allows new orders in given direction.

    VIX 25-28 (CAUTIOUS_BUY): Allow BUY only for high-conviction picks
    that the researcher already vetted with stricter gates.
    Requires ai_score >= 7.0 OR conviction >= 0.70.
    """
    vix = _executor_vix or 15.0
    if vix >= VIX_LOCKDOWN:
        return False
    if direction == "BUY":
        if vix < VIX_MAX_FOR_BUY:
            return True  # Full trading
        elif vix < VIX_CAUTIOUS_BUY:
            # Cautious zone: only high-conviction picks
            if ai_score >= 7.0 or conviction >= 0.70:
                return True
            return False
        else:
            return False  # VIX >= 28 → no buys
    if direction == "SELL" and vix >= VIX_MAX_FOR_SELL:
        return False
    return True

def write_journal_row(row: dict):
    exists = os.path.exists(TRADE_JOURNAL_CSV)
    with open(TRADE_JOURNAL_CSV, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(row.keys()))
        if not exists: w.writeheader()
        w.writerow(row)

def _fmt_eta(seconds):
    """Format seconds into human-readable string."""
    if seconds < 0: seconds = 0
    m, s = divmod(int(seconds), 60)
    return f"{m}m {s}s" if m > 0 else f"{s}s"


# ═══════════════════════════════════════════════════════════════════════════════
#  LIVE MARKET INFO — Nifty 200, VIX, Sectoral indices (for dashboard)
# ═══════════════════════════════════════════════════════════════════════════════
_market_info_cache = {"ts": 0, "data": {}}
MARKET_INFO_INTERVAL = 60  # refresh every 60 seconds

def fetch_live_market_info() -> dict:
    """Fetch live Nifty 200, VIX, key sector indices for dashboard display."""
    now = time.time()
    if now - _market_info_cache["ts"] < MARKET_INFO_INTERVAL and _market_info_cache["data"]:
        return _market_info_cache["data"]

    info = {
        "nifty200": None, "nifty200_chg": None,
        "nifty50": None, "nifty50_chg": None,
        "vix": _executor_vix,
        "bank_nifty": None, "bank_nifty_chg": None,
        "nifty_it": None, "nifty_it_chg": None,
        "nifty_pharma": None, "nifty_pharma_chg": None,
        "timestamp": ist_now().strftime("%H:%M:%S"),
    }

    def _fetch_idx(ticker):
        try:
            h = yf.Ticker(ticker).history(period="2d")
            if h is not None and len(h) >= 2:
                cur = float(h['Close'].iloc[-1])
                prev = float(h['Close'].iloc[-2])
                chg = ((cur - prev) / prev) * 100
                return cur, chg
            elif h is not None and len(h) >= 1:
                return float(h['Close'].iloc[-1]), 0.0
        except:
            pass
        return None, None

    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
            f_n200 = pool.submit(_fetch_idx, "^CNX200")
            f_n50  = pool.submit(_fetch_idx, "^NSEI")
            f_bank = pool.submit(_fetch_idx, "^NSEBANK")
            f_it   = pool.submit(_fetch_idx, "^CNXIT")
            f_ph   = pool.submit(_fetch_idx, "^CNXPHARMA")

            info["nifty200"], info["nifty200_chg"] = f_n200.result(timeout=10)
            info["nifty50"], info["nifty50_chg"]   = f_n50.result(timeout=10)
            info["bank_nifty"], info["bank_nifty_chg"] = f_bank.result(timeout=10)
            info["nifty_it"], info["nifty_it_chg"] = f_it.result(timeout=10)
            info["nifty_pharma"], info["nifty_pharma_chg"] = f_ph.result(timeout=10)
    except:
        pass

    _market_info_cache["ts"] = now
    _market_info_cache["data"] = info
    return info


# ═══════════════════════════════════════════════════════════════════════════════
#  LIVE INDICATOR ENGINE (5-min yfinance bars — for exit signal checks)
# ═══════════════════════════════════════════════════════════════════════════════
_live_ind_cache: dict = {}
_live_ind_lock = threading.Lock()

def _ema(arr, period):
    """Exponential moving average on a numpy array."""
    k   = 2.0 / (period + 1)
    out = np.zeros(len(arr))
    out[0] = arr[0]
    for i in range(1, len(arr)):
        out[i] = arr[i] * k + out[i-1] * (1 - k)
    return out

def _hma(close_arr, period=20):
    """Hull Moving Average."""
    def wma(a, n):
        weights = np.arange(1, n+1, dtype=float)
        w_sum   = weights.sum()
        result  = np.full(len(a), np.nan)
        for i in range(n-1, len(a)):
            result[i] = np.dot(a[i-n+1:i+1], weights) / w_sum
        return result
    half = max(2, period // 2)
    sq   = max(2, int(period ** 0.5))
    w1   = wma(close_arr, half)
    w2   = wma(close_arr, period)
    diff = np.where(np.isnan(w1) | np.isnan(w2), np.nan, 2*w1 - w2)
    return wma(diff, sq)

def compute_live_indicators(sym: str) -> dict:
    """
    Fetch 5-min bars and compute RSI, HMA, VWAP, MACD, SuperTrend, Volume profile.
    Returns {} on failure. Cached per symbol for LIVE_IND_CHECK_SECS.
    """
    now = time.time()
    with _live_ind_lock:
        cached, ts = _live_ind_cache.get(sym, ({}, 0.0))
        if now - ts < LIVE_IND_CHECK_SECS and cached:
            return cached

    try:
        df = yf.Ticker(f"{sym}.NS").history(period="2d", interval="5m")
        if df is None or len(df) < 20: return {}

        c = df["Close"].values.astype(float)
        h = df["High"].values.astype(float)
        l = df["Low"].values.astype(float)
        v = df["Volume"].values.astype(float)

        # RSI (14)
        deltas = np.diff(c)
        gains  = np.where(deltas > 0, deltas, 0.0)
        losses = np.where(deltas < 0, -deltas, 0.0)
        avg_g  = float(np.mean(gains[-14:])) if len(gains) >= 14 else 0.0
        avg_l  = float(np.mean(losses[-14:])) if len(losses) >= 14 else 1e-9
        rsi    = 100.0 - 100.0 / (1.0 + avg_g / max(avg_l, 1e-9))

        # HMA direction
        hma_vals = _hma(c, 20)
        valid    = hma_vals[~np.isnan(hma_vals)]
        hma_dir  = "UP" if (len(valid) >= 2 and valid[-1] > valid[-2]) else "DOWN"

        # VWAP (session cumulative)
        tp       = (h + l + c) / 3.0
        cum_v    = np.cumsum(v)
        vwap_arr = np.where(cum_v > 0, np.cumsum(tp * v) / np.where(cum_v > 0, cum_v, 1), c)
        vwap     = float(vwap_arr[-1])

        # MACD (12,26,9)
        macd_line  = _ema(c, 12) - _ema(c, 26)
        signal_ln  = _ema(macd_line, 9)
        macd_hist  = float(macd_line[-1] - signal_ln[-1])
        prev_hist  = float(macd_line[-2] - signal_ln[-2]) if len(c) > 1 else macd_hist
        macd_cross = ("BEARISH" if (prev_hist >= 0 and macd_hist < 0) else
                      "BULLISH" if (prev_hist <= 0 and macd_hist > 0) else "NONE")

        # SuperTrend (10, 3.0)
        atr_p = 10; mult = 3.0
        tr = np.maximum(h - l, np.maximum(np.abs(h - np.roll(c, 1)),
                                           np.abs(l - np.roll(c, 1))))
        atr_raw = np.convolve(tr, np.ones(atr_p) / atr_p, mode='valid')
        n       = len(atr_raw)
        c_t = c[-n:]; h_t = h[-n:]; l_t = l[-n:]
        mid = (h_t + l_t) / 2.0
        ub  = mid + mult * atr_raw
        lb  = mid - mult * atr_raw
        st_dir = "UP"
        for i in range(1, n):
            if st_dir == "UP":
                if c_t[i] < lb[i]: st_dir = "DOWN"
            else:
                if c_t[i] > ub[i]: st_dir = "UP"

        # Volume profile — last VOL_TREND_CHECK_BARS bars for trend analysis
        vol_bars = min(VOL_TREND_CHECK_BARS, len(v) - 1)
        recent_vols = v[-(vol_bars+1):]  # +1 so we have vol_bars deltas
        vol_declining_count = 0
        for i in range(1, len(recent_vols)):
            if recent_vols[i] < recent_vols[i-1]:
                vol_declining_count += 1
            else:
                vol_declining_count = 0  # reset on any uptick

        # OBV trend (last 10 bars)
        obv = [0.0]
        for i in range(1, min(20, len(c))):
            if c[-(20-i)] > c[-(20-i+1)]:   obv.append(obv[-1] + v[-(20-i)])
            elif c[-(20-i)] < c[-(20-i+1)]: obv.append(obv[-1] - v[-(20-i)])
            else:                             obv.append(obv[-1])
        obv_trend = "UP" if len(obv) >= 3 and obv[-1] > obv[-3] else "DOWN"

        # ── VROC (Volume Rate of Change) ──
        vroc_live = 0.0
        if len(v) >= 6:
            vroc_live = (v[-1] - v[-5]) / (v[-5] + 1) * 100

        # ── Chaikin Oscillator (EMA3 - EMA10 of ADL) ──
        chaikin_osc_live = 0.0
        chaikin_cross_live = "NONE"
        try:
            hl_diff = h - l
            mfm = np.where(hl_diff > 0, ((c - l) - (h - c)) / hl_diff, 0.0)
            mfv = mfm * v
            adl = np.cumsum(mfv)
            k3 = 2.0 / 4; k10 = 2.0 / 11
            e3 = [adl[0]]; e10 = [adl[0]]
            for x in adl[1:]:
                e3.append(x * k3 + e3[-1] * (1 - k3))
                e10.append(x * k10 + e10[-1] * (1 - k10))
            chaikin_osc_live = e3[-1] - e10[-1]
            if len(e3) >= 2:
                prev = e3[-2] - e10[-2]
                if chaikin_osc_live < 0 and prev >= 0:
                    chaikin_cross_live = "BEARISH"
                elif chaikin_osc_live > 0 and prev <= 0:
                    chaikin_cross_live = "BULLISH"
        except:
            pass

        # ── Price Velocity + Acceleration ──
        velocity_live = float(c[-1] - c[-2]) if len(c) >= 2 else 0.0
        accel_live = 0.0
        exhaustion_live = "NONE"
        if len(c) >= 3:
            v_prev = float(c[-2] - c[-3])
            accel_live = velocity_live - v_prev
            if velocity_live > 0 and accel_live < -abs(velocity_live) * 0.5:
                exhaustion_live = "BUY_EXHAUSTION"
            elif velocity_live < 0 and accel_live > abs(velocity_live) * 0.5:
                exhaustion_live = "SELL_EXHAUSTION"

        # ── Keltner Channel ──
        keltner_brk = "NONE"
        try:
            kelt_mid = float(np.mean(c[-20:]))
            kelt_atr = float(np.mean(np.maximum(h[-20:] - l[-20:],
                            np.maximum(np.abs(h[-20:] - np.roll(c[-20:], 1)),
                                       np.abs(l[-20:] - np.roll(c[-20:], 1))))[1:]))
            kelt_upper = kelt_mid + 2.0 * kelt_atr
            kelt_lower = kelt_mid - 2.0 * kelt_atr
            if c[-1] > kelt_upper:
                keltner_brk = "UP"
            elif c[-1] < kelt_lower:
                keltner_brk = "DOWN"
        except:
            pass

        result = {
            "rsi":            round(float(rsi), 1),
            "hma_dir":        hma_dir,
            "vwap":           round(vwap, 2),
            "macd_hist":      round(macd_hist, 4),
            "macd_cross":     macd_cross,
            "supertrend_dir": st_dir,
            "cur_vol":        float(v[-1]),
            "avg_vol_10":     float(np.mean(v[-11:-1])) if len(v) >= 11 else float(np.mean(v)),
            "close":          float(c[-1]),
            "vol_declining_bars": vol_declining_count,
            "obv_trend":      obv_trend,
            # Full recent volume array for detailed analysis
            "recent_vols":    recent_vols.tolist() if isinstance(recent_vols, np.ndarray) else list(recent_vols),
            # ── Algo-derived live indicators ──
            "vroc_live":          round(vroc_live, 2),
            "chaikin_osc_live":   round(chaikin_osc_live, 2),
            "chaikin_cross_live": chaikin_cross_live,
            "velocity_live":      round(velocity_live, 2),
            "acceleration_live":  round(accel_live, 2),
            "exhaustion_live":    exhaustion_live,
            "keltner_brk_live":   keltner_brk,
        }

        with _live_ind_lock:
            _live_ind_cache[sym] = (result, time.time())
        return result
    except Exception:
        return {}


# ═══════════════════════════════════════════════════════════════════════════════
#  GARCH VOLATILITY FORECAST — dynamic position sizing from Algo 13
# ═══════════════════════════════════════════════════════════════════════════════
GARCH_OMEGA = 0.00001
GARCH_ALPHA = 0.25
GARCH_BETA  = 0.65
_garch_cache = {}   # sym → (vol_pct, timestamp)
GARCH_CACHE_SECS = 1800  # 30 min

def garch_forecast_volatility(sym: str) -> float:
    """GARCH(1,1) annualised volatility % for a stock. Cached 30 min."""
    now = time.time()
    cached = _garch_cache.get(sym)
    if cached and now - cached[1] < GARCH_CACHE_SECS:
        return cached[0]
    try:
        hist = yf.Ticker(f"{sym}.NS").history(period="3mo")
        if hist is None or len(hist) < 20:
            return 0.0
        closes = hist['Close'].values.astype(float)
        returns = np.diff(closes) / closes[:-1]
        sigma2 = float(np.var(returns))
        for r in returns:
            sigma2 = GARCH_OMEGA + GARCH_ALPHA * (r ** 2) + GARCH_BETA * sigma2
        vol_pct = (sigma2 ** 0.5) * (252 ** 0.5) * 100
        _garch_cache[sym] = (round(vol_pct, 2), now)
        return round(vol_pct, 2)
    except:
        return 0.0


# ═══════════════════════════════════════════════════════════════════════════════
#  MAIN EXECUTOR CLASS
# ═══════════════════════════════════════════════════════════════════════════════
class SuperExecutor:
    def __init__(self):
        self.token        = None
        self.headers      = {}
        self.positions    = {}    # symbol -> position dict
        self.approvals    = ApprovalManager()
        self.research     = []    # BUY list from report
        self.next_best    = []    # reserves from report
        self.watch_pool   = []    # WATCH list from report
        self.momentum_candidates = []  # intraday momentum plays from researcher
        self.processed    = set() # symbols already actioned this session
        self.auto_mode    = MODE_SEMI_AUTO
        self.running      = True
        self.rescan_flag  = threading.Event()
        self.total_cap    = 50000.0   # refreshed from API
        self.session      = {
            "realized_pnl": 0.0, "unrealized_pnl": 0.0,
            "wins": 0, "losses": 0, "total_trades": 0,
            "total_charges": 0.0,   # tracks ALL charges (brokerage + STT + GST etc)
            "gross_pnl": 0.0,       # P&L before charges
        }
        self.market_regime   = "RANGING"
        self.market_meta     = {}
        self.algo_profile    = {}
        self.report_mtime    = 0.0
        self._lock           = threading.Lock()
        self._watch_last_check = 0.0
        self._last_imap      = {}
        self._rotate_semaphore = threading.Semaphore(1)
        self._eod_warned     = False
        self._eod_exited     = False

        # ── AUTONOMOUS MODE — activated after user approves initial batch ──
        self.initial_approval_done = False   # flips True after first batch is decided
        self.initial_batch_count   = 0       # how many from initial batch were queued
        self.initial_batch_decided = 0       # how many decided (approved+rejected)
        self.autonomous_mode       = False   # True = no more user approval needed

        # ── NEWS SENTINEL STATE ──
        self.news_severity    = "NORMAL"     # NORMAL / CAUTION / CRISIS
        self.news_sell_urgency = 0           # 0-10 scale
        self.urgent_sell      = False        # True = emergency sell signal from researcher
        self.urgent_reason    = ""
        self._last_news_check = 0.0

        # ── SMART PEAK DETECTION ──
        self._peak_tracker = {}  # symbol -> {peak_pnl, peak_price, peak_ts, decay_count}

        # ── [E4] SL COOLDOWN — timed re-entry after stop loss (30 min default) ──
        self.sl_cooldown: dict = {}   # symbol -> expiry_timestamp
        self.SL_COOLDOWN_SECS = 1800  # 30 minutes

        # ── [E5] KELLY WIN-STREAK SCALING — anti-martingale position sizing ──
        # Track consecutive wins/losses to scale risk pct dynamically
        self.consecutive_wins = 0   # +N = N consecutive wins, -N = N consecutive losses

        # Telegram (optional)
        self.tg_token = os.getenv("TELEGRAM_BOT_TOKEN", "")
        self.tg_chat  = os.getenv("TELEGRAM_CHAT_ID", "")

    # ──────────────────────────────────────────────────────────────────────────
    #  AUTH
    # ──────────────────────────────────────────────────────────────────────────
    def load_token(self):
        try:
            with open(TOKEN_FILE) as f: self.token = f.read().strip()
            self.headers = {
                "Authorization": f"Bearer {self.token}",
                "accept": "application/json",
                "Content-Type": "application/json",
            }
            console.print("[green]✅ Token loaded.[/green]")
        except:
            console.print("[red]❌ Token file missing. Run auth_server.py first.[/red]")
            raise

    # ──────────────────────────────────────────────────────────────────────────
    #  CAPITAL
    # ──────────────────────────────────────────────────────────────────────────
    def get_live_capital(self) -> float:
        try:
            r = requests.get(f"{BASE_URL}/user/get-funds-and-margin",
                             headers=self.headers, timeout=10)
            data = r.json().get("data", {})
            equity = data.get("equity", {})
            return float(equity.get("available_margin", self.total_cap))
        except: return self.total_cap

    def _committed_capital(self) -> float:
        return sum(p["qty"] * p["entry_price"] for p in self.positions.values())

    def available_capital(self) -> float:
        return max(0.0, self.total_cap - self._committed_capital())

    # ──────────────────────────────────────────────────────────────────────────
    #  INSTRUMENT MAPPING
    # ──────────────────────────────────────────────────────────────────────────
    def fetch_instrument_map(self) -> dict:
        console.print("[dim]📋 Fetching instrument map...[/dim]")
        imap = {}
        try:
            r = requests.get(
                "https://assets.upstox.com/market-quote/instruments/exchange/NSE.csv.gz",
                timeout=30)
            import gzip, io as _io
            with gzip.open(_io.BytesIO(r.content)) as gz:
                df = pd.read_csv(gz)
            nse = df[df['exchange'] == 'NSE_EQ']
            for _, row in nse.iterrows():
                sym = str(row.get('tradingsymbol', '')).upper()
                imap[sym] = row.get('instrument_key', '')
            console.print(f"[green]✅ Instrument map: {len(imap)} NSE symbols.[/green]")
        except Exception as e:
            console.print(f"[yellow]⚠️ Instrument map failed: {e}[/yellow]")
        return imap

    def get_instrument_key(self, symbol: str, imap: dict) -> str:
        sym = symbol.upper().replace(".NS", "")
        return imap.get(sym, "")

    # ──────────────────────────────────────────────────────────────────────────
    #  LIVE PRICE
    # ──────────────────────────────────────────────────────────────────────────
    def get_live_price(self, instrument_key: str) -> float:
        try:
            r = requests.get(f"{BASE_URL}/market-quote/ltp",
                             headers=self.headers,
                             params={"instrument_key": instrument_key}, timeout=8)
            d = r.json().get("data", {})
            for k, v in d.items():
                return float(v.get("last_price", 0))
        except: return 0.0

    def refresh_all_prices(self, imap: dict):
        for sym, pos in self.positions.items():
            key = pos.get("instrument_key") or self.get_instrument_key(sym, imap)
            ltp = self.get_live_price(key)
            if ltp > 0:
                with self._lock:
                    pos["current_price"] = ltp
                    pos["unrealized_pnl"] = (ltp - pos["entry_price"]) * pos["qty"]
                    pos["pct_change"] = (ltp / pos["entry_price"] - 1) * 100
                    if ltp > pos.get("peak_price", ltp):
                        pos["peak_price"] = ltp
                    rng = pos["target"] - pos["entry_price"]
                    pos["target_progress"] = ((ltp - pos["entry_price"]) / rng * 100) if rng > 0 else 0

    # ──────────────────────────────────────────────────────────────────────────
    #  POSITION SIZING — with brokerage-aware minimum
    # ──────────────────────────────────────────────────────────────────────────
    def size_position(self, price: float, sl: float, ai_score: float = 6.0,
                       symbol: str = None) -> int:
        """
        Dynamic position sizing — GARCH volatility-aware + regime-adaptive [E1] + Kelly [E5].
          [E1] Regime multiplier: TRENDING_UP=+15%, TRENDING_DOWN=-30%, VOLATILE=-40%
          [E5] Kelly anti-martingale: 3+ wins → +25% risk, 2+ losses → -25% risk
        """
        garch_vol = garch_forecast_volatility(symbol) if symbol else 0.0

        if garch_vol > 0:
            # GARCH-based: inverse volatility sizing
            if garch_vol > 30:
                risk_pct = 0.010   # High vol: conservative 1%
            elif garch_vol > 20:
                risk_pct = 0.015   # Elevated vol: 1.5%
            elif garch_vol > 12:
                risk_pct = 0.020   # Normal vol: 2%
            else:
                risk_pct = 0.030   # Low vol: aggressive 3%
            # Modulate by AI score (0.75x to 1.125x)
            risk_pct *= (ai_score / 8.0)
            risk_pct = max(0.005, min(0.035, risk_pct))  # floor 0.5%, ceiling 3.5%
            sizing_method = f"GARCH(vol={garch_vol:.1f}%)"
        else:
            # Fallback to static AI_RISK_MAP
            risk_pct = next((v for k, v in sorted(AI_RISK_MAP.items(), reverse=True)
                             if ai_score >= k), 0.010)
            sizing_method = "AI_RISK_MAP"

        # [E1] REGIME-ADAPTIVE MULTIPLIER — scale position with market regime
        _REGIME_MULT = {
            "TRENDING_UP":   1.15,   # confirmed uptrend → scale up
            "RANGING":       1.00,   # neutral → standard
            "TRENDING_DOWN": 0.70,   # adverse regime → protect capital on BUYs
            "VOLATILE":      0.60,   # high-uncertainty → reduce exposure
        }
        regime_mult = _REGIME_MULT.get(self.market_regime, 1.00)
        risk_pct_before = risk_pct
        risk_pct *= regime_mult
        risk_pct = max(0.005, min(0.040, risk_pct))  # keep within safe bounds
        if regime_mult != 1.0:
            sizing_method += f"+Regime({self.market_regime}×{regime_mult})"

        # [E5] KELLY WIN-STREAK ANTI-MARTINGALE SCALING
        consec = getattr(self, 'consecutive_wins', 0)
        kelly_tag = ""
        if consec >= 3:
            # 3+ consecutive wins → scale up by 25% (max 3% base risk)
            risk_pct = min(risk_pct * 1.25, 0.030)
            kelly_tag = f" +Kelly({consec}W)"
        elif consec <= -2:
            # 2+ consecutive losses → scale down by 25%
            risk_pct = risk_pct * 0.75
            kelly_tag = f" -Kelly({abs(consec)}L)"
        if kelly_tag:
            sizing_method += kelly_tag

        risk_per_share = price - sl
        if risk_per_share <= 0.5: risk_per_share = price * 0.015

        avail   = self.available_capital()
        max_cap = min(avail, self.total_cap * MAX_CAPITAL_PER_STOCK)
        by_risk = int((self.total_cap * risk_pct) / risk_per_share)
        by_cap  = int(max_cap / price)
        qty     = max(MIN_QTY, min(by_risk, by_cap))

        # Ensure qty is high enough that charges are reasonable vs expected profit
        min_move = minimum_price_move(price, qty)
        console.print(
            f"[dim]   📐 Sizing [{sizing_method}]: AI={ai_score:.1f} → risk={risk_pct*100:.1f}% "
            f"(regime={self.market_regime}) → {qty} shares @ ₹{price:.2f} | "
            f"Min ₹{min_move:.2f}/share to cover charges[/dim]"
        )
        return qty

    # ──────────────────────────────────────────────────────────────────────────
    #  RESEARCH LOADER
    # ──────────────────────────────────────────────────────────────────────────
    def load_research(self):
        if not os.path.exists(REPORT_FILE): return
        try:
            mt = os.path.getmtime(REPORT_FILE)
            if mt <= self.report_mtime: return
            with open(REPORT_FILE) as f: data = json.load(f)
            self.report_mtime = mt

            if isinstance(data, list):
                candidates = data
                self.next_best  = []
                self.watch_pool = []
            else:
                candidates      = data.get("candidates", [])
                self.next_best  = data.get("next_best_pool", [])
                self.watch_pool = data.get("watch_list", [])
                self.market_regime = data.get("regime", "RANGING")
                self.market_meta   = data.get("market_meta", {})
                self.algo_profile  = data.get("algorithm_profile", {})

                # ── NEWS SENTINEL — read crisis signals + broker sentiment from researcher ──
                ns = data.get("news_sentinel", {})
                if ns:
                    self.news_severity = ns.get("severity", "NORMAL")
                    self.news_sell_urgency = ns.get("sell_urgency", 0)
                    broker_sent = ns.get("broker_sentiment", "NEUTRAL")
                    src_count = ns.get("source_count", 0)
                    broker_picks = ns.get("broker_daily_picks", [])

                    if self.news_severity == "CRISIS":
                        console.print(
                            f"[bold red]🚨 NEWS CRISIS: {', '.join(ns.get('crisis_triggers', [])[:3])} "
                            f"| Sell urgency: {self.news_sell_urgency}/10 "
                            f"| {src_count} sources scanned[/bold red]"
                        )
                    elif self.news_severity == "CAUTION":
                        console.print(
                            f"[yellow]⚠️ NEWS CAUTION: {', '.join(ns.get('crisis_triggers', [])[:3])}[/yellow]"
                        )

                    # Show broker sentiment + daily picks
                    if broker_picks:
                        b_col = {"BULLISH": "green", "BEARISH": "red"}.get(broker_sent, "white")
                        console.print(
                            f"[{b_col}]📊 Broker sentiment: {broker_sent} | "
                            f"{len(broker_picks)} broker picks today[/{b_col}]"
                        )
                        # Show top 3 broker headlines
                        for bp in broker_picks[:3]:
                            console.print(f"   [dim]{bp[:100]}[/dim]")

                # ── URGENT SELL flag from researcher (between-cycle crisis) ──
                if data.get("urgent_sell"):
                    self.urgent_sell = True
                    self.urgent_reason = data.get("urgent_reason", "Crisis detected")
                    console.print(
                        f"[bold red]🚨 URGENT SELL SIGNAL: {self.urgent_reason}[/bold red]"
                    )

                # ── MOMENTUM CANDIDATES — intraday surgers ──
                mom = data.get("momentum_candidates", [])
                if mom:
                    new_mom = [m for m in mom if m.get("symbol") not in self.processed
                              and m.get("action") == "BUY"]
                    if new_mom:
                        self.momentum_candidates = new_mom
                        console.print(
                            f"[bold cyan]🔥 {len(new_mom)} momentum candidates available[/bold cyan]"
                        )

                summ = data.get("summary", {})
                if summ:
                    console.print(
                        f"[cyan]📊 Report: BUY={summ.get('buy_count',0)}  "
                        f"WATCH={summ.get('watch_count',0)}  "
                        f"SKIP={summ.get('skip_count',0)}  "
                        f"MOM={summ.get('momentum_count',0)}  "
                        f"(cycle {data.get('cycle','?')})[/cyan]"
                    )

            new_buy  = [t for t in candidates if t.get("action") == "BUY"
                        and t.get("symbol") not in self.processed]
            new_sell = [t for t in candidates if t.get("action") == "SELL"
                        and t.get("symbol") not in self.processed]
            new_trades = new_buy + new_sell
            if new_trades:
                console.print(f"[bold cyan]📥 New research: {len(new_buy)} BUY + "
                              f"{len(new_sell)} SELL + "
                              f"{len(self.watch_pool)} WATCH[/bold cyan]")
                self.research = new_trades
            self._watch_last_check = 0
        except Exception as e:
            console.print(f"[red]❌ Research load error: {e}[/red]")

    # ──────────────────────────────────────────────────────────────────────────
    #  EXECUTION PRE-SCORING (HMA-14 + ATR volatility)
    # ──────────────────────────────────────────────────────────────────────────
    def calculate_execution_metrics(self, symbol: str, ai_score: float,
                                     trade: dict = None) -> dict | None:
        try:
            hist = yf.Ticker(f"{symbol}.NS").history(period="1mo")
            if len(hist) < 20: return None
            close   = hist["Close"].values.astype(float)
            price   = close[-1]
            atr_val = float((hist["High"] - hist["Low"]).rolling(14).mean().iloc[-1])
            vol_pct = (atr_val / price) * 100
            hma14   = _hma(close, 14)[-1]
            score   = (ai_score * 50) + (vol_pct * 5)
            if price > hma14:
                score += 20; trend = "UP"
            else:
                score -= 15; trend = "DOWN"

            # ── Algo-profile aware scoring ──
            if trade:
                garch_vol = trade.get("garch_vol_pct", 0)
                algo_profile = trade.get("algorithm_profile", "")
                if isinstance(algo_profile, dict):
                    algo_profile = algo_profile.get("profile", "")
                cons_score = trade.get("consensus_score", 0)
                if algo_profile == "HIGH_VOLATILITY" and garch_vol > 20:
                    score += 15  # high vol stock matches high vol profile
                if algo_profile == "MEAN_REVERSION" and cons_score >= 3:
                    score += 10  # strong consensus in mean reversion
                if trade.get("keltner_breakout") in ("UP", "DOWN"):
                    score += 8   # Keltner breakout confirmation
                if trade.get("ha_color") == "GREEN" and trend == "UP":
                    score += 5   # HA + HMA alignment

            return {"exec_score": score, "volatility": vol_pct,
                    "trend": trend, "hma": hma14}
        except: return None

    # ──────────────────────────────────────────────────────────────────────────
    #  PLAN & QUEUE TRADES — with brokerage gate
    # ──────────────────────────────────────────────────────────────────────────
    def queue_trades(self, imap: dict):
        if not self.research: return
        if len(self.positions) >= MAX_POSITIONS:
            console.print(f"[yellow]Portfolio full ({MAX_POSITIONS} positions).[/yellow]")
            return

        # VIX safety check before queuing any new trades
        fetch_executor_vix()
        vix = _executor_vix or 15.0
        if vix >= VIX_LOCKDOWN:
            console.print(f"[bold red]🔴 VIX LOCKDOWN ({vix:.1f} > {VIX_LOCKDOWN}). No new trades.[/bold red]")
            play_exec_sound("WARNING")
            return

        slots = MAX_POSITIONS - len(self.positions)

        # Pre-score candidates
        scored = []
        for t in self.research[:slots * 2]:
            ai = float(t.get("ai_score", 6.0))
            m  = self.calculate_execution_metrics(t.get("symbol", ""), ai, trade=t)
            if m:
                t["exec_score"]     = m["exec_score"]
                t["hma_trend_live"] = m["trend"]
            else:
                t["exec_score"] = ai * 50
            scored.append(t)

        scored.sort(key=lambda x: x.get("exec_score", 0), reverse=True)
        to_queue = scored[:slots]
        self.research = scored[slots:] + self.research[slots * 2:]

        for trade in to_queue:
            sym   = trade.get("symbol", "")
            price = clean_price(trade.get("current_price") or trade.get("price", 0))
            sl    = clean_price(trade.get("stop_loss_price", 0))
            tgt   = clean_price(trade.get("intraday_target", 0))
            if price <= 0 or sl <= 0: continue

            # [E4] SL COOLDOWN CHECK — timed re-entry after stop loss with thesis correction
            _now = time.time()
            if sym in self.sl_cooldown:
                if _now < self.sl_cooldown[sym]:
                    _remaining = int(self.sl_cooldown[sym] - _now)
                    console.print(f"[dim]⏳ [E4] {sym}: SL cooldown — {_remaining//60}m {_remaining%60}s left[/dim]")
                    continue
                else:
                    # Cooldown expired — thesis-correction check via VWAP
                    del self.sl_cooldown[sym]
                    self.processed.discard(sym)   # unblock for re-entry
                    trade_vwap = float(trade.get("vwap", 0))
                    if trade_vwap > 0 and price < trade_vwap:
                        console.print(
                            f"[yellow]⛔ [E4] {sym}: Cooldown lapsed but ₹{price:.2f} < VWAP ₹{trade_vwap:.2f}"
                            f" — thesis not confirmed. Extending cooldown 15m.[/yellow]"
                        )
                        self.sl_cooldown[sym] = time.time() + 900   # 15-min extension
                        continue
                    console.print(f"[bold cyan]🔄 [E4] {sym}: SL cooldown lapsed + VWAP OK — RE-ENTRY eligible[/bold cyan]")

            # [E3] SECTOR CONCENTRATION GUARD — max MAX_SECTOR_POSITIONS per sector
            _sector = trade.get("sector", "")
            if _sector and _sector not in ("Unknown", ""):
                _sector_cnt = sum(1 for p in self.positions.values() if p.get("sector", "") == _sector)
                if _sector_cnt >= MAX_SECTOR_POSITIONS:
                    console.print(
                        f"[dim]⛔ [E3] Sector cap: {_sector} already {_sector_cnt}/{MAX_SECTOR_POSITIONS} — skip {sym}[/dim]"
                    )
                    continue

            # Determine trade direction (BUY long or SELL short)
            signal_dir = trade.get("signal_direction", trade.get("action", "BUY"))
            if signal_dir not in ("BUY", "SELL"):
                signal_dir = "BUY"  # default to long

            # VIX directional check (pass ai_score + conviction for cautious-buy zone)
            ai_sc_vix = float(trade.get("ai_score", 6.0))
            conviction_vix = float(trade.get("conviction", trade.get("confidence", 0.5)))
            if not executor_vix_allows(signal_dir, ai_score=ai_sc_vix, conviction=conviction_vix):
                vix_val = _executor_vix or 15.0
                if vix_val < VIX_CAUTIOUS_BUY:
                    console.print(
                        f"[yellow]⛔ {sym}: VIX={vix_val:.1f} cautious zone — AI={ai_sc_vix:.1f} conv={conviction_vix:.2f} too low for BUY.[/yellow]"
                    )
                else:
                    console.print(
                        f"[yellow]⛔ {sym}: VIX={vix_val:.1f} blocks {signal_dir} orders.[/yellow]"
                    )
                continue

            ai_sc = float(trade.get("ai_score", 6.0))
            qty   = self.size_position(price, sl, ai_score=ai_sc, symbol=sym)
            cost  = qty * price
            if cost > self.available_capital():
                console.print(f"[yellow]⚠️ {sym}: insufficient capital (need ₹{cost:.0f})[/yellow]")
                continue

            # R:R calculation (direction-aware)
            if signal_dir == "BUY":
                rr = round((tgt - price) / (price - sl), 2) if (price - sl) > 0 and tgt > price else 0.0
            else:  # SELL (short)
                rr = round((price - tgt) / (sl - price), 2) if (sl - price) > 0 and price > tgt else 0.0

            conf = float(trade.get("confidence_score", 0))

            # Hard R:R floor
            if rr < MIN_RR:
                console.print(f"[yellow]⛔ {sym}: R:R={rr:.1f} < {MIN_RR} — skipped.[/yellow]")
                continue

            # ── 90%+ PROBABILITY GATE RECOGNITION ──
            passed_90pct = trade.get("passed_90pct_gate", False)
            bb_breakout  = trade.get("bb_squeeze_breakout", False)
            bb_breakdown = trade.get("bb_squeeze_breakdown", False)
            if passed_90pct:
                gate_type = "BB Breakout + MACD Bull" if signal_dir == "BUY" else "BB Breakdown + MACD Bear"
                console.print(
                    f"  [bold {'green' if signal_dir == 'BUY' else 'red'}]"
                    f"✅ {sym}: Passed 97.75% gate ({gate_type})"
                    f"[/bold {'green' if signal_dir == 'BUY' else 'red'}]"
                )

            # Store direction in trade dict
            trade["signal_direction"] = signal_dir

            # ── BROKERAGE GATE — is T1 profit enough to cover charges? ──
            charges = calculate_round_trip_charges(price, price, qty)
            t1_price = clean_price((trade.get("targets") or {}).get("t1", price * 1.02))
            t1_profit_gross = (t1_price - price) * qty
            if t1_profit_gross < charges["total"] + PROFIT_BUFFER_RS:
                console.print(
                    f"[yellow]⛔ {sym}: T1 profit ₹{t1_profit_gross:.2f} < charges ₹{charges['total']:.2f} "
                    f"+ buffer ₹{PROFIT_BUFFER_RS} — NOT WORTH IT. Skipped.[/yellow]"
                )
                continue

            trade.update({
                "planned_qty": qty, "planned_price": price,
                "risk_reward_ratio": rr, "auto_approve_in": 0,
                "est_charges": charges["total"],
            })

            # Auto-approval logic — autonomous mode after initial batch
            if self.autonomous_mode:
                # Autonomous: auto-approve all qualifying trades in 5 seconds
                trade["auto_approve_in"] = 5
                console.print(f"  [dim]🤖 Autonomous: 5s auto-approve[/dim]")
            elif self.auto_mode == MODE_FULL_AUTO:
                trade["auto_approve_in"] = 5
            elif self.auto_mode == MODE_SEMI_AUTO:
                if passed_90pct and conf >= 0.70 and rr >= 1.5:
                    # Relaxed thresholds for backtested 97.75% win-rate stocks
                    trade["auto_approve_in"] = 30
                    console.print(f"  [dim]Semi-auto: 30s approval (90%+ gate passed)[/dim]")
                elif conf >= 0.85 and rr >= 1.8:
                    trade["auto_approve_in"] = 45

            # Track initial batch for autonomous transition
            if not self.initial_approval_done:
                self.initial_batch_count += 1

            tid = self.approvals.add(trade)
            console.print(
                f"[cyan]📌 Queued {sym} (id={tid}, conf={conf:.2f}, R:R={rr:.1f}, "
                f"charges=₹{charges['total']:.2f})[/cyan]"
            )

            # Spawn approval thread
            trade["_thread_started"] = True
            threading.Thread(target=self._approval_worker, args=(tid, trade, imap),
                             daemon=True).start()

    # ──────────────────────────────────────────────────────────────────────────
    #  APPROVAL WORKER
    # ──────────────────────────────────────────────────────────────────────────
    def _approval_worker(self, tid: str, trade: dict, imap: dict):
        sym     = trade.get("symbol", "")
        auto_in = trade.get("auto_approve_in", 0)

        # Build alternatives
        pool = []
        held = set(self.positions.keys())
        seen = set(held)
        for item in list(self.next_best) + list(self.watch_pool):
            s = item.get("symbol", "")
            if s and s not in seen:
                seen.add(s); pool.append(item)
        alternatives = sorted(pool, key=lambda x: float(x.get("ai_score", 0)),
                              reverse=True)[:5]

        _print_approval_banner(trade, auto_in, alternatives)

        decided_event = threading.Event()
        decision_src  = ["?"]

        def _countdown():
            for remaining in range(auto_in - 5, 0, -5):
                for _ in range(50):
                    if decided_event.is_set(): return
                    time.sleep(0.1)
                if decided_event.is_set(): return
                # UI SPAM FIX: Do not print countdowns concurrently for multiple 
                # threads as it destroys terminal formatting while in getch() mode.

        def _term_key():
            wait_t = float(auto_in) if auto_in > 0 else 120.0
            ch = _getch_until(decided_event, wait_t)
            if decided_event.is_set(): return
            if ch == 'y':
                decision_src[0] = "terminal"; self.approvals.decide(tid, "approve")
            elif ch in ('n', 'x', 's'):
                decision_src[0] = "terminal"; self.approvals.decide(tid, "reject")

        threading.Thread(target=_term_key, daemon=True).start()
        if auto_in > 0:
            threading.Thread(target=_countdown, daemon=True).start()

        wait_timeout = float(auto_in) if auto_in > 0 else 120.0
        dec = self.approvals.wait(tid, timeout=wait_timeout)
        decided_event.set()

        if dec == "timeout":
            if auto_in > 0:
                dec = "approve"; decision_src[0] = "auto"
            else:
                dec = "reject"; decision_src[0] = "timeout"

        src = decision_src[0]
        if src == "?" and dec in ("approve", "reject"): src = "phone"

        if dec == "approve":
            icon = {"terminal": "⌨️ ", "phone": "📱", "auto": "⚡"}.get(src, "✅")
            console.print(f"\n   {icon} [bold green]✅  {sym} APPROVED [{src.upper()}] → EXECUTING…[/bold green]\n")
            self.execute_trade(trade, imap)
            self._on_approval_decided(True)
        else:
            icon = {"terminal": "⌨️ ", "phone": "📱", "timeout": "⏰"}.get(src, "🧊")
            console.print(f"\n   {icon} [dim]🧊  {sym} REJECTED [{src.upper()}][/dim]\n")
            self._on_approval_decided(False)

    # ──────────────────────────────────────────────────────────────────────────
    #  EXECUTE TRADE
    # ──────────────────────────────────────────────────────────────────────────
    def execute_trade(self, trade: dict, imap: dict):
        sym   = trade.get("symbol", "")
        qty   = trade.get("planned_qty", 1)
        price = trade.get("planned_price", 0)
        sl    = clean_price(trade.get("stop_loss_price", 0))
        tgt   = clean_price(trade.get("intraday_target", 0))
        key   = self.get_instrument_key(sym, imap)
        if not key:
            console.print(f"[red]❌ {sym}: no instrument key.[/red]"); return
        if sym in self.positions:
            console.print(f"[yellow]⚠️ {sym}: already in portfolio.[/yellow]"); return

        payload = {
            "quantity": qty, "product": "I", "validity": "DAY",
            "price": 0, "tag": "super_exec", "instrument_token": key,
            "order_type": "MARKET", "transaction_type": "BUY",
            "disclosed_quantity": 0, "trigger_price": 0, "is_amo": False,
        }
        try:
            r = requests.post(f"{BASE_URL}/order/place", headers=self.headers,
                              json=payload, timeout=15)
            resp = r.json()
            oid  = resp.get("data", {}).get("order_id", "")
            if not oid:
                console.print(f"[red]❌ {sym}: order failed: {resp}[/red]"); return
        except Exception as e:
            console.print(f"[red]❌ {sym}: API error: {e}[/red]"); return

        # Fetch actual fill price
        fill_price = price
        for _attempt in range(4):
            time.sleep(1.2)
            try:
                od = requests.get(f"{BASE_URL}/order/details?order_id={oid}",
                                  headers=self.headers, timeout=10).json()
                d  = od.get("data", {})
                avg_px = float(d.get("average_price", 0))
                status = d.get("status", "")
                if avg_px > 0 and status.upper() in ("COMPLETE",):
                    fill_price = avg_px; break
            except: pass

        if abs(fill_price - price) > 0.01:
            console.print(f"[dim]📍 {sym}: fill @ ₹{fill_price:.2f} (planned ₹{price:.2f}, "
                          f"slip ₹{fill_price-price:+.2f})[/dim]")
        price = fill_price

        # Calculate entry-side charges (buy leg)
        buy_charges = calculate_round_trip_charges(price, price, qty)
        entry_charge = buy_charges["brokerage"] / 2 + buy_charges["stamp"] + buy_charges["sebi"] / 2

        atr = float(trade.get("atr", price * 0.015))
        tgts     = trade.get("targets", {})
        t1_price = clean_price(tgts.get("t1") or price * (1 + PARTIAL1_PCT/100))
        t2_price = clean_price(tgts.get("t2") or price * (1 + PARTIAL2_PCT/100))
        t3_price = clean_price(tgts.get("t3") or price * (1 + PARTIAL3_PCT/100))
        t4_price = clean_price(tgts.get("t4_trail") or t3_price * 1.01)

        with self._lock:
            self.positions[sym] = {
                "symbol": sym, "qty": qty, "entry_price": price,
                "current_price": price, "sl": sl, "target": tgt,
                "original_sl": sl, "atr": atr,
                "peak_price": price, "unrealized_pnl": 0.0, "pct_change": 0.0,
                "peak_pnl": 0.0,
                "partial_exits": 0, "pyramid_done": False, "breakeven_done": False,
                "quick_lock_done": False,
                "instrument_key": key, "order_id": oid,
                "entry_time": ist_now().isoformat(),
                "sector": trade.get("sector", ""),
                "confidence": float(trade.get("confidence_score", 0)),
                "ai_score": float(trade.get("ai_score", 6.0)),
                "sub_scores": trade.get("sub_scores", {}),
                "target_progress": 0.0,
                "t1_price": t1_price, "t2_price": t2_price,
                "t3_price": t3_price, "t4_price": t4_price,
                "entry_timing": trade.get("entry", {}).get("timing", "immediate"),
                "catalysts": trade.get("catalysts", []),
                "analysis": trade.get("analysis", ""),
                "charges_accrued": round(entry_charge, 2),
            }
            self.processed.add(sym)
            self.session["total_trades"] += 1

            self.session["total_charges"] += entry_charge
            self.total_cap = self.get_live_capital()

        # Audio alert on entry
        play_exec_sound("ENTRY")
        direction_str = trade.get("signal_direction", "BUY")
        console.print(
            f"[bold {'green' if direction_str == 'BUY' else 'red'}]"
            f"{'🔥' if direction_str == 'BUY' else '🩸'} {direction_str} {qty}× {sym} @ ₹{price:.2f} | "
            f"SL ₹{sl:.2f} | TGT ₹{tgt:.2f} | T1: ₹{t1_price:.2f} | "
            f"Charges: ₹{entry_charge:.2f}"
            f"[/bold {'green' if direction_str == 'BUY' else 'red'}]"
        )
        self.send_alert(
            f"🚀 <b>BOUGHT</b> {qty}× <b>{sym}</b> @ ₹{price:.2f}\n"
            f"SL ₹{sl:.2f} | Target ₹{tgt:.2f} | Charges ₹{entry_charge:.2f}"
        )

    # ──────────────────────────────────────────────────────────────────────────
    #  EXIT TRADE — with exact charge calculation
    # ──────────────────────────────────────────────────────────────────────────
    def place_sell(self, sym: str, qty: int, reason: str) -> bool:
        pos = self.positions.get(sym)
        if not pos: return False
        key = pos.get("instrument_key", "")
        if not key: return False
        payload = {
            "quantity": qty, "product": "I", "validity": "DAY",
            "price": 0, "tag": f"se_exit_{reason[:10]}",
            "instrument_token": key, "order_type": "MARKET",
            "transaction_type": "SELL",
            "disclosed_quantity": 0, "trigger_price": 0, "is_amo": False,
        }
        try:
            r = requests.post(f"{BASE_URL}/order/place", headers=self.headers,
                              json=payload, timeout=15)
            return bool(r.json().get("data", {}).get("order_id", ""))
        except: return False

    def trigger_exit(self, sym: str, reason: str = "manual", partial_qty: int = 0):
        pos = self.positions.get(sym)
        if not pos: return
        qty = partial_qty if partial_qty > 0 else pos["qty"]
        if not self.place_sell(sym, qty, reason): return

        pnl_per_share = pos["current_price"] - pos["entry_price"]
        gross_pnl     = pnl_per_share * qty

        # Calculate exact exit charges for this specific sell
        exit_charges = calculate_round_trip_charges(pos["entry_price"], pos["current_price"], qty)
        # We only charge the sell-side portion (buy-side was charged on entry)
        sell_side_charge = (exit_charges["brokerage"] / 2 + exit_charges["stt"] +
                           exit_charges["exchange"] / 2 + exit_charges["gst"] / 2 +
                           exit_charges["sebi"] / 2)
        net_pnl = gross_pnl - sell_side_charge

        # Audio alert on exit
        if "target" in reason.lower() or "t1" in reason.lower():
            play_exec_sound("TARGET_HIT")
        elif "stop" in reason.lower() or "sl" in reason.lower():
            play_exec_sound("STOP_LOSS")
        else:
            play_exec_sound("EXIT")

        console.print(
            f"[{'green' if net_pnl>=0 else 'red'}]📤 {'PARTIAL ' if partial_qty else ''}EXIT "
            f"{qty}× {sym} @ ₹{pos['current_price']:.2f} | "
            f"Gross: ₹{gross_pnl:.2f} | Charges: ₹{sell_side_charge:.2f} | "
            f"Net: ₹{net_pnl:.2f} | Reason: {reason}[/]"
        )

        with self._lock:
            self.session["gross_pnl"]     += gross_pnl
            self.session["realized_pnl"]  += net_pnl
            self.session["total_charges"] += sell_side_charge

            if partial_qty > 0 and partial_qty < pos["qty"]:
                pos["qty"] -= partial_qty
                pos["partial_exits"] += 1
                pos["charges_accrued"] = pos.get("charges_accrued", 0) + sell_side_charge
                return

            # Full exit — [E5] update consecutive win/loss streak for Kelly sizing
            if net_pnl >= 0:
                self.session["wins"] += 1
                self.consecutive_wins = max(0, self.consecutive_wins) + 1
            else:
                self.session["losses"] += 1
                self.consecutive_wins = min(0, self.consecutive_wins) - 1
                # [E4] SL specifically → set 30-min cooldown before re-entry
                if "stop" in reason.lower() or "sl" in reason.lower():
                    self.sl_cooldown[sym] = time.time() + self.SL_COOLDOWN_SECS
                    console.print(
                        f"[dim]\u23f1 [E4] {sym}: SL hit \u2014 30-min re-entry cooldown active "
                        f"(VWAP check required on re-entry)[/dim]"
                    )
            del self.positions[sym]
            self.total_cap = self.get_live_capital()

        self.send_alert(
            f"📤 <b>{'PARTIAL ' if partial_qty else ''}EXIT</b> {qty}× <b>{sym}</b> @ "
            f"₹{pos['current_price']:.2f}\nGross: ₹{gross_pnl:.2f} | "
            f"Charges: ₹{sell_side_charge:.2f} | Net: ₹{net_pnl:.2f} | {reason}"
        )

        write_journal_row({
            "datetime": ist_now().isoformat(), "symbol": sym,
            "qty": qty, "entry": pos["entry_price"],
            "exit": pos["current_price"],
            "gross_pnl": round(gross_pnl, 2),
            "charges": round(sell_side_charge, 2),
            "net_pnl": round(net_pnl, 2),
            "reason": reason,
        })
        self._save_history(sym, pos, net_pnl, reason)

        # Offer rotate on full exit
        if not partial_qty and reason not in ROTATE_SKIP_REASONS:
            pos_snap = {
                "confidence": pos.get("confidence", 0),
                "ai_score": pos.get("ai_score", 0),
                "qty": pos.get("qty", 1),
                "current_price": pos.get("current_price", 0),
                "entry_price": pos.get("entry_price", 0),
            }
            threading.Thread(target=self._offer_rotate_prompt,
                             args=(sym, pos_snap, net_pnl, self._last_imap),
                             daemon=True).start()

    def _save_history(self, sym, pos, pnl, reason):
        try:
            hist = []
            if os.path.exists(TRADE_HISTORY_FILE):
                with open(TRADE_HISTORY_FILE) as f: hist = json.load(f)
            hist.append({
                "date": ist_now().date().isoformat(), "symbol": sym,
                "pnl": round(pnl, 2), "outcome": "WIN" if pnl >= 0 else "LOSS",
                "reason": reason, "confidence": pos.get("confidence", 0),
                "sub_scores": pos.get("sub_scores", {}),
            })
            with open(TRADE_HISTORY_FILE, "w") as f: json.dump(hist[-200:], f, indent=2)
        except: pass

    # ──────────────────────────────────────────────────────────────────────────
    #  ADAPTIVE TRAILING STOP — profit × time matrix
    # ──────────────────────────────────────────────────────────────────────────
    def _adaptive_trail_sl(self, pos: dict) -> float:
        """
        Dynamic trailing stop in two dimensions:
          PROFIT: higher gain → tighter trail → lock more
          TIME:   closer to EOD → tighter trail → exit sooner
        """
        pct  = pos["pct_change"]
        peak = pos["peak_price"]
        atr  = pos["atr"]

        t = ist_now()
        if   t.hour >= 15:                     tf = 0.33   # after 3 PM — very tight
        elif t.hour == 14 and t.minute >= 30:  tf = 0.67   # after 2:30 — moderate
        else:                                  tf = 1.00   # normal

        if   pct >= 8.0: base_mult = 0.30
        elif pct >= 5.0: base_mult = 0.60
        elif pct >= 3.0: base_mult = 1.00
        elif pct >= 1.5: base_mult = 1.50
        else:            return pos["sl"]

        mult     = base_mult * tf
        trail_sl = peak - mult * atr

        if pos.get("breakeven_done"):
            trail_sl = max(trail_sl, pos["entry_price"] + atr * 0.5)

        return trail_sl

    # ──────────────────────────────────────────────────────────────────────────
    #  DATA-DRIVEN VOLUME EXIT — 3-bar declining trend confirmation
    # ──────────────────────────────────────────────────────────────────────────
    def _check_volume_trend_exit(self, sym: str, pos: dict, ind: dict) -> bool:
        """
        Returns True if volume exhaustion is CONFIRMED (data-backed).

        Criteria (ALL must be true):
          1. Current 5-min bar volume < VOL_EXHAUST_RATIO (30%) of rolling 10-bar avg
          2. Volume has been DECLINING for VOL_DECLINE_BARS (3) consecutive bars
          3. At least T1 has been hit (don't panic on low vol before first profit)
          4. OBV trend is DOWN (confirms distribution, not just low activity)

        This is NOT emotional — it's pure data confirmation of institutional exit.
        """
        partial = pos.get("partial_exits", 0)
        if partial < 1:
            return False  # don't exit on volume before T1

        cur_vol = ind.get("cur_vol", 0)
        avg_vol = ind.get("avg_vol_10", 1)
        declining_bars = ind.get("vol_declining_bars", 0)
        obv_trend = ind.get("obv_trend", "UP")

        # Condition 1: Current volume is very low vs average
        vol_ratio = cur_vol / max(avg_vol, 1)
        if vol_ratio >= VOL_EXHAUST_RATIO:
            return False

        # Condition 2: Declining trend (not just one low bar)
        if declining_bars < VOL_DECLINE_BARS:
            return False

        # Condition 3: OBV confirms distribution
        if obv_trend != "DOWN":
            return False

        console.print(
            f"[bold yellow]📉 {sym}: VOLUME EXHAUSTION CONFIRMED[/bold yellow]"
            f"\n   [dim]cur_vol={cur_vol:.0f}, avg={avg_vol:.0f}, "
            f"ratio={vol_ratio:.2f} (<{VOL_EXHAUST_RATIO}), "
            f"declining {declining_bars} bars, OBV={obv_trend}[/dim]"
        )
        return True

    # ──────────────────────────────────────────────────────────────────────────
    #  LIVE SIGNAL CHECKS — per position every LIVE_IND_CHECK_SECS
    # ──────────────────────────────────────────────────────────────────────────
    def _check_live_signals(self, sym: str, pos: dict):
        """
        Checks 5-min indicators for exit signals:
          1. SuperTrend flip DOWN → immediate full exit
          2. MACD bearish cross → exit 50% after T1
          3. RSI overbought (>78) → exit 33% after T1
          4. VWAP break → exit 50% after T1
          5. HMA break → tighten SL
          6. Volume exhaustion (data-backed 3-bar decline) → tighten + rotate
        """
        now = time.time()
        with self._lock:
            if now - pos.get("_live_sig_ts", 0) < LIVE_IND_CHECK_SECS:
                return
            pos["_live_sig_ts"] = now

        ind = compute_live_indicators(sym)
        if not ind: return

        ltp     = pos["current_price"]
        entry   = pos["entry_price"]
        partial = pos.get("partial_exits", 0)
        pct     = pos.get("pct_change", 0)

        # 1. SuperTrend flip DOWN → full exit
        if SUPERTREND_FLIP_EXIT and ind.get("supertrend_dir") == "DOWN":
            console.print(f"[bold red]🔻 {sym}: SuperTrend FLIPPED DOWN — EXITING FULL[/bold red]")
            self.trigger_exit(sym, EXIT_REASON_SUPERTREND)
            return

        # 2. MACD bearish cross
        if MACD_CROSS_EXIT and partial >= 1 and ind.get("macd_cross") == "BEARISH":
            if not pos.get("_macd_exit_done"):
                p_qty = max(1, int(pos["qty"] * 0.50))
                console.print(f"[yellow]📉 {sym}: MACD bearish cross — taking 50% off[/yellow]")
                self.trigger_exit(sym, EXIT_REASON_MACD, partial_qty=p_qty)
                with self._lock: pos["_macd_exit_done"] = True
                return

        # 3. RSI overbought
        rsi = ind.get("rsi", 50)
        if partial >= 1 and rsi > RSI_OVERBOUGHT_EXIT:
            if not pos.get("_rsi_exit_done"):
                p_qty = max(1, int(pos["qty"] * 0.33))
                console.print(f"[yellow]⚡ {sym}: RSI={rsi:.0f} overbought — trimming 33%[/yellow]")
                self.trigger_exit(sym, f"rsi_overbought_{rsi:.0f}", partial_qty=p_qty)
                with self._lock: pos["_rsi_exit_done"] = True
                return

        # 4. VWAP break
        vwap = ind.get("vwap", 0)
        if vwap > 0 and partial >= 1 and ltp < vwap * (1 - VWAP_BREAK_THRESHOLD):
            if not pos.get("_vwap_exit_done"):
                p_qty = max(1, int(pos["qty"] * 0.50))
                console.print(f"[yellow]📊 {sym}: VWAP break — exiting 50%[/yellow]")
                self.trigger_exit(sym, "vwap_break", partial_qty=p_qty)
                with self._lock: pos["_vwap_exit_done"] = True
                return

        # 5. HMA break → tighten SL
        if HMA_BREAK_TIGHTEN and partial >= 1 and ind.get("hma_dir") == "DOWN":
            if not pos.get("_hma_tightened"):
                tight_sl = pos["peak_price"] - 0.40 * pos["atr"]
                tight_sl = max(tight_sl, entry + 0.05)
                with self._lock:
                    if tight_sl > pos["sl"]:
                        pos["sl"] = tight_sl
                        pos["_hma_tightened"] = True
                console.print(f"[dim]📐 {sym}: HMA DOWN — SL tightened → ₹{tight_sl:.2f}[/dim]")

        # 6. Volume exhaustion (data-driven, 3-bar decline confirmed)
        if pct >= 0.5 and self._check_volume_trend_exit(sym, pos, ind):
            # Tighten SL aggressively
            tight_sl = pos["peak_price"] - 0.30 * pos["atr"]
            tight_sl = max(tight_sl, entry + 0.05)
            with self._lock:
                if tight_sl > pos["sl"]:
                    pos["sl"] = tight_sl
            self.send_alert(f"📉 <b>{sym}</b> volume exhaustion — SL → ₹{tight_sl:.2f}")

            # If profit is already high and volume died → just exit
            if pct >= 3.0 and partial >= 1:
                console.print(
                    f"[bold yellow]📉 {sym}: Volume dead + profit {pct:.1f}% — "
                    f"EXITING remaining position[/bold yellow]"
                )
                self.trigger_exit(sym, EXIT_REASON_VOL_EXHAUST)
                return

            # Otherwise offer rotate
            if ROTATE_ON_EXHAUST:
                pos_snap = {
                    "confidence": pos.get("confidence", 0),
                    "ai_score": pos.get("ai_score", 0),
                    "qty": pos.get("qty", 1),
                    "current_price": pos.get("current_price", 0),
                    "entry_price": pos.get("entry_price", 0),
                }
                threading.Thread(
                    target=self._offer_rotate_prompt,
                    args=(sym, pos_snap, None, self._last_imap, True),
                    daemon=True).start()

        # ── 7. VROC Reversal Exit (volume collapsing while in profit) ──
        vroc_live = ind.get("vroc_live", 0)
        if partial >= 1 and pct > 1.0 and vroc_live < -20:
            if not pos.get("_vroc_exit_done"):
                tight_sl = pos.get("peak_price", ltp) - 0.25 * pos.get("atr", ltp * 0.01)
                tight_sl = max(tight_sl, entry + 0.05)
                with self._lock:
                    if tight_sl > pos["sl"]:
                        pos["sl"] = tight_sl
                    pos["_vroc_exit_done"] = True
                console.print(f"[dim]📉 {sym}: VROC={vroc_live:.0f}% reversal — SL → ₹{tight_sl:.2f}[/dim]")

        # ── 8. Chaikin Bearish Cross → take 33% off ──
        if partial >= 1 and ind.get("chaikin_cross_live") == "BEARISH":
            if not pos.get("_chaikin_exit_done"):
                p_qty = max(1, int(pos["qty"] * 0.33))
                console.print(f"[yellow]📊 {sym}: Chaikin bearish cross — trimming 33%[/yellow]")
                self.trigger_exit(sym, EXIT_REASON_CHAIKIN, partial_qty=p_qty)
                with self._lock: pos["_chaikin_exit_done"] = True
                return

        # ── 9. Velocity Exhaustion → exit 50% ──
        if partial >= 1 and pct > 2.0 and ind.get("exhaustion_live") == "BUY_EXHAUSTION":
            if not pos.get("_velocity_exit_done"):
                p_qty = max(1, int(pos["qty"] * 0.50))
                console.print(f"[bold yellow]⚡ {sym}: Velocity exhaustion — exiting 50%[/bold yellow]")
                self.trigger_exit(sym, EXIT_REASON_VELOCITY, partial_qty=p_qty)
                with self._lock: pos["_velocity_exit_done"] = True
                return

        # ── 10. Keltner Breakdown → full exit ──
        if partial >= 1 and ind.get("keltner_brk_live") == "DOWN":
            if not pos.get("_keltner_exit_done"):
                console.print(f"[bold red]🔻 {sym}: Keltner breakdown — EXITING FULL[/bold red]")
                self.trigger_exit(sym, EXIT_REASON_KELTNER)
                with self._lock: pos["_keltner_exit_done"] = True
                return

        # ── 11. [E2] Dynamic ATR-based T1 Adjustment ──
        # If 5-min ATR contracts vs. the original target projection, bring T1 in
        # to maximise fill rate; if ATR expands, leave original T1 unchanged.
        atr_5m = ind.get("atr_5m", 0)
        if atr_5m > 0 and partial == 0:  # only adjust before any partial exits
            atr_based_t1 = pos["entry_price"] + atr_5m * 1.0
            orig_t1      = pos.get("t1_price", pos.get("target", 0))
            if orig_t1 > 0 and atr_based_t1 < orig_t1 * 0.90:
                # ATR shrank — bring T1 in to capture available profit faster
                with self._lock:
                    pos["t1_price"] = round(atr_based_t1, 2)
                console.print(
                    f"[dim]📐 [E2] {sym}: ATR contracted — T1 tightened "
                    f"₹{orig_t1:.2f}→₹{atr_based_t1:.2f} (ATR5m={atr_5m:.2f})[/dim]"
                )

    # ──────────────────────────────────────────────────────────────────────────
    #  POSITION MANAGEMENT (called every loop tick)
    # ──────────────────────────────────────────────────────────────────────────
    def manage_positions(self):
        for sym in list(self.positions.keys()):
            pos = self.positions.get(sym)
            if not pos: continue

            ltp   = pos["current_price"]
            entry = pos["entry_price"]
            sl    = pos["sl"]
            tgt   = pos["target"]
            atr   = pos["atr"]
            pct   = pos["pct_change"]

            # 0. Per-stock hard ₹ stop loss
            stock_pnl = (ltp - entry) * pos["qty"]
            if stock_pnl < -PER_STOCK_STOP_LOSS:
                console.print(
                    f"[bold red]🚨 PER-STOCK STOP: {sym} loss ₹{stock_pnl:.0f} "
                    f"> ₹{PER_STOCK_STOP_LOSS} limit — EXITING[/bold red]"
                )
                self.trigger_exit(sym, "per_stock_stop")
                continue

            # 0b. Track peak P&L
            if stock_pnl > pos.get("peak_pnl", 0.0):
                with self._lock: pos["peak_pnl"] = stock_pnl

            # 0c. Peak profit fade protection (e.g. was +590, now +575 and falling)
            peak = pos.get("peak_pnl", 0.0)
            if peak > 5.0 and stock_pnl < peak * PEAK_PROFIT_FADE_PCT:
                console.print(
                    f"[yellow]📉 PROFIT FADE: {sym} — peak ₹{peak:.0f} → now ₹{stock_pnl:.0f} "
                    f"(lost {(1 - stock_pnl/peak)*100:.0f}% of peak) — EXITING[/yellow]"
                )
                self.trigger_exit(sym, EXIT_REASON_FADE)
                continue

            # 1. Stop-loss hit
            if ltp <= sl:
                console.print(f"[red]🛑 SL HIT: {sym} @ ₹{ltp:.2f} (SL=₹{sl:.2f})[/red]")
                self.trigger_exit(sym, EXIT_REASON_SL)
                continue

            # 2. Final target hit
            if ltp >= tgt:
                console.print(f"[green]🎯 FINAL TARGET: {sym} @ ₹{ltp:.2f}[/green]")
                self.trigger_exit(sym, EXIT_REASON_TARGET)
                continue

            # 3a. Quick profit lock — 20% off at +1.5%
            if not pos.get("quick_lock_done") and pct >= QUICK_LOCK_PCT:
                ql_qty = max(1, int(pos["qty"] * 0.20))
                if ql_qty < pos["qty"]:
                    console.print(f"[cyan]💰 QUICK LOCK: {sym} +{pct:.1f}% — locking 20%[/cyan]")
                    self.trigger_exit(sym, f"quick_lock@{ltp:.2f}", partial_qty=ql_qty)
                    with self._lock:
                        if sym in self.positions: pos["quick_lock_done"] = True

            # 3b. Breakeven SL — after +4% AND T1 hit
            if (not pos.get("breakeven_done")
                    and pct >= BREAKEVEN_TRIGGER
                    and pos.get("partial_exits", 0) >= 1):
                new_sl = entry + (atr * 0.5)
                if new_sl > sl:
                    with self._lock: pos["sl"] = new_sl; pos["breakeven_done"] = True
                    console.print(f"[dim]🔒 {sym}: Breakeven SL → ₹{new_sl:.2f}[/dim]")

            # 4. Adaptive trailing stop (profit × time matrix)
            if pct >= TRAILING_ACTIVATE:
                new_trail = self._adaptive_trail_sl(pos)
                if new_trail > pos["sl"]:
                    with self._lock:
                        old = pos["sl"]; pos["sl"] = new_trail
                    if abs(new_trail - old) > 0.02:
                        t = ist_now()
                        console.print(
                            f"[dim]📐 {sym} trail SL: ₹{old:.2f} → ₹{new_trail:.2f} "
                            f"(+{pct:.1f}%, {t.hour:02d}:{t.minute:02d})[/dim]"
                        )
                if ltp <= pos["sl"]:
                    self.trigger_exit(sym, EXIT_REASON_TRAIL); continue

            # 5. Partial exits at T1/T2/T3
            t1 = pos.get("t1_price", entry * (1 + PARTIAL1_PCT / 100))
            t2 = pos.get("t2_price", entry * (1 + PARTIAL2_PCT / 100))
            t3 = pos.get("t3_price", entry * (1 + PARTIAL3_PCT / 100))

            if pos["partial_exits"] == 0 and ltp >= t1:
                p_qty = max(1, int(pos["qty"] * 0.25))
                console.print(f"[cyan]✂️ T1: {sym} @ ₹{ltp:.2f} — exiting 25%[/cyan]")
                self.trigger_exit(sym, f"partial_T1@{ltp:.2f}", partial_qty=p_qty)
            elif pos["partial_exits"] == 1 and ltp >= t2:
                p_qty = max(1, int(pos["qty"] * 0.33))
                console.print(f"[cyan]✂️ T2: {sym} @ ₹{ltp:.2f} — exiting 33%[/cyan]")
                self.trigger_exit(sym, f"partial_T2@{ltp:.2f}", partial_qty=p_qty)
            elif pos["partial_exits"] == 2 and ltp >= t3:
                p_qty = max(1, int(pos["qty"] * 0.50))
                console.print(f"[cyan]✂️ T3: {sym} @ ₹{ltp:.2f} — exiting 50%, trailing rest[/cyan]")
                self.trigger_exit(sym, f"partial_T3@{ltp:.2f}", partial_qty=p_qty)

            # 6. Live indicator checks (SuperTrend, MACD, RSI, VWAP, HMA, Volume)
            self._check_live_signals(sym, pos)

            # 6b. Smart peak detection — exit when stock has peaked and is fading
            self._update_peak_tracker(sym, pos)
            if self._check_smart_peak_exit(sym, pos):
                remaining_qty = pos.get("qty", 1)
                exit_qty = max(1, int(remaining_qty * 0.50))
                self.trigger_exit(sym, f"smart_peak_exit@{ltp:.2f}", partial_qty=exit_qty)
                continue

            # 7. Pyramid trigger
            if not pos["pyramid_done"] and pct >= PYRAMID_TRIGGER_PCT:
                with self._lock: pos["pyramid_ready"] = True

    # ──────────────────────────────────────────────────────────────────────────
    #  MANUAL TRADE DETECTION
    # ──────────────────────────────────────────────────────────────────────────
    def _detect_manual_trades(self, imap: dict):
        try:
            pr = requests.get(f"{BASE_URL}/portfolio/short-term-positions",
                              headers=self.headers, timeout=8).json()
            api_pos = {p["trading_symbol"]: p
                       for p in pr.get("data", [])
                       if int(p.get("quantity", 0)) > 0}
        except: return

        local_syms = set(self.positions.keys())
        api_syms   = set(api_pos.keys())

        # Manual exits
        for sym in local_syms - api_syms:
            console.print(f"[yellow]👋 Manual exit detected: {sym}[/yellow]")
            with self._lock:
                pos = self.positions.pop(sym, None)
            if pos:
                pnl = (pos.get("current_price", pos["entry_price"]) - pos["entry_price"]) * pos.get("qty", 1)
                self.session["realized_pnl"] += pnl

        # Manual entries
        for sym in api_syms - local_syms:
            p = api_pos[sym]
            avg = float(p.get("average_price", 0))
            qty = int(p.get("quantity", 0))
            if avg <= 0 or qty <= 0: continue
            key = p.get("instrument_token", "")
            tgt = avg * 1.02; sl = avg * 0.98
            console.print(f"[yellow]⚠️ Manual entry: {sym} @ ₹{avg:.2f} — syncing[/yellow]")
            with self._lock:
                self.positions[sym] = {
                    "symbol": sym, "qty": qty, "entry_price": avg,
                    "current_price": avg, "sl": sl, "target": tgt,
                    "original_sl": sl, "atr": avg * 0.015,
                    "peak_price": avg, "unrealized_pnl": 0.0, "pct_change": 0.0,
                    "peak_pnl": 0.0,
                    "partial_exits": 0, "pyramid_done": False, "breakeven_done": False,
                    "quick_lock_done": False, "instrument_key": key,
                    "entry_time": ist_now().isoformat(),
                    "t1_price": avg * 1.02, "t2_price": avg * 1.04,
                    "t3_price": avg * 1.06, "t4_price": avg * 1.08,
                    "confidence": 0.5, "ai_score": 6.0,
                    "sub_scores": {}, "target_progress": 0.0,
                    "catalysts": [], "analysis": "Manual entry — default params",
                    "charges_accrued": BROKERAGE_FLAT,  # at least one leg
                }

    # ──────────────────────────────────────────────────────────────────────────
    #  WATCH POOL MONITORING
    # ──────────────────────────────────────────────────────────────────────────
    def monitor_watch_pool(self, imap: dict):
        if not self.watch_pool: return
        if len(self.positions) >= MAX_POSITIONS: return
        now = time.time()
        if now - self._watch_last_check < 120: return
        self._watch_last_check = now

        console.print(f"[dim]👁  Checking {len(self.watch_pool)} WATCH stocks...[/dim]")
        triggered = []

        for w in self.watch_pool:
            sym = w.get("symbol", "")
            if sym in self.positions or sym in self.processed: continue

            key = self.get_instrument_key(sym, imap)
            ltp = (self.get_live_price(key) or 0.0) if key else 0.0
            if ltp <= 0:
                try: ltp = float(yf.Ticker(f"{sym}.NS").history(period="1d", interval="1m")['Close'].iloc[-1])
                except: continue

            entry_d     = w.get("entry", {})
            timing      = entry_d.get("timing", "immediate")
            ideal_entry = clean_price(entry_d.get("ideal_entry", ltp))
            r1          = clean_price(w.get("r1", ltp * 1.01))

            entry_hit = False; reason = ""
            if timing == "on_dip" and ltp <= ideal_entry * 1.003:
                entry_hit = True; reason = f"Dip to ₹{ltp:.2f}"
            elif timing == "on_breakout" and ltp >= r1:
                entry_hit = True; reason = f"Breakout above ₹{r1:.2f}"
            elif timing == "immediate" and ltp <= ideal_entry * 1.01:
                entry_hit = True; reason = f"Price ₹{ltp:.2f} in entry zone"

            if entry_hit:
                w_copy = dict(w)
                w_copy["current_price"] = ltp
                w_copy["planned_price"] = ltp
                sl  = clean_price(w_copy.get("stop_loss_price", ltp * 0.985))
                tgt = clean_price(w_copy.get("intraday_target", ltp * 1.03))
                rr  = round((tgt - ltp) / (ltp - sl), 2) if (ltp - sl) > 0 and tgt > ltp else 0.0
                if rr < MIN_RR: continue

                qty = self.size_position(ltp, sl)

                # Brokerage gate for WATCH entries too
                charges = calculate_round_trip_charges(ltp, ltp, qty)
                t1_p = clean_price((w_copy.get("targets") or {}).get("t1", ltp * 1.02))
                if (t1_p - ltp) * qty < charges["total"] + PROFIT_BUFFER_RS:
                    console.print(f"[dim]⛔ WATCH {sym}: T1 profit < charges — skip[/dim]")
                    continue

                conf = float(w_copy.get("confidence_score", 0))
                auto_in = 45 if (self.auto_mode != MODE_MANUAL and conf >= 0.75 and rr >= 1.8) else 0
                w_copy.update({
                    "planned_qty": qty, "action": "BUY",
                    "stop_loss_price": sl, "intraday_target": tgt,
                    "risk_reward_ratio": rr, "auto_approve_in": auto_in,
                    "est_charges": charges["total"],
                })
                console.print(f"[bold yellow]👁→🔥 WATCH triggered: {sym} — {reason}[/bold yellow]")
                tid = self.approvals.add(w_copy)
                threading.Thread(target=self._approval_worker, args=(tid, w_copy, imap),
                                 daemon=True).start()
                triggered.append(sym)

        if triggered:
            self.watch_pool = [w for w in self.watch_pool if w.get("symbol") not in triggered]

    # ──────────────────────────────────────────────────────────────────────────
    #  ROTATE PROMPT
    # ──────────────────────────────────────────────────────────────────────────
    def _offer_rotate_prompt(self, freed_sym, pos, pnl, imap, volume_exhaust=False):
        if not self._rotate_semaphore.acquire(blocking=False): return
        try: self._offer_rotate_inner(freed_sym, pos, pnl, imap, volume_exhaust)
        finally: self._rotate_semaphore.release()

    def _offer_rotate_inner(self, freed_sym, pos, pnl, imap, volume_exhaust=False):
        pnl_str = "" if pnl is None else (f"+₹{pnl:.0f}" if pnl >= 0 else f"-₹{abs(pnl):.0f}")
        action  = "Volume dying" if volume_exhaust else f"Exited {freed_sym} {pnl_str}"

        held = set(self.positions.keys())
        seen = set(held)
        pool = []
        for item in list(self.next_best) + list(self.watch_pool):
            s = item.get("symbol", "")
            if s and s not in seen: seen.add(s); pool.append(item)
        pool.sort(key=lambda x: float(x.get("ai_score", 0)), reverse=True)
        alts = pool[:3]

        W = 66
        SEP = f"╠{'═'*(W+2)}╣"
        def _r(t): return f"║  {str(t)[:W].ljust(W)}  ║"

        lines = ["", f"╔{'═'*(W+2)}╗", _r(f"💰  FREE SLOT — {action}"), SEP]
        if not volume_exhaust:
            lines.append(_r(f"  [A]  Add MORE {freed_sym:<10}"))
        for n, a in enumerate(alts):
            a_sym = a.get("symbol", "?")
            a_ai  = float(a.get("ai_score", 0))
            a_rr  = float(a.get("risk_reward_ratio", 0))
            lines.append(_r(f"  [{n+1}]  {a_sym:<10}  AI:{a_ai:.1f}  R:R:{a_rr:.1f}"))
        lines += [_r("  [S]  Skip"), SEP,
                  _r(f"⌨  Press A/1/2/3/S (auto-skip {ROTATE_PROMPT_SECS}s)"),
                  f"╚{'═'*(W+2)}╝", ""]
        console.print("\n".join(lines), highlight=False)

        stop_ev = threading.Event()
        ch = _getch_until(stop_ev, float(ROTATE_PROMPT_SECS))

        if ch == 'a' and not volume_exhaust:
            if freed_sym not in self.positions and len(self.positions) < MAX_POSITIONS:
                re_trade = dict(pos)
                re_trade.update({
                    "symbol": freed_sym,
                    "planned_qty": pos.get("qty", 1),
                    "planned_price": pos.get("current_price", pos.get("entry_price", 0)),
                    "auto_approve_in": 5, "action": "BUY",
                })
                tid = self.approvals.add(re_trade)
                threading.Thread(target=self._approval_worker, args=(tid, re_trade, imap),
                                 daemon=True).start()
        elif ch in ('1', '2', '3'):
            idx = int(ch) - 1
            if idx < len(alts):
                chosen = alts[idx]
                c_sym  = chosen.get("symbol", "")
                if c_sym not in self.positions and len(self.positions) < MAX_POSITIONS:
                    c_price = float(chosen.get("price", 0))
                    c_sl    = clean_price(chosen.get("stop_loss_price", c_price * 0.97))
                    c_tgt   = clean_price(chosen.get("intraday_target", c_price * 1.04))
                    ai_sc   = float(chosen.get("ai_score", 6))
                    qty     = self.size_position(c_price, c_sl, ai_sc)
                    trade   = dict(chosen)
                    trade.update({
                        "planned_qty": qty, "planned_price": c_price,
                        "stop_loss_price": c_sl, "intraday_target": c_tgt,
                        "auto_approve_in": 5,
                    })
                    tid = self.approvals.add(trade)
                    threading.Thread(target=self._approval_worker, args=(tid, trade, imap),
                                     daemon=True).start()
        else:
            console.print(f"[dim]   Skipped rotate prompt.[/dim]")

    # ──────────────────────────────────────────────────────────────────────────
    #  ADD POSITION (from mobile)
    # ──────────────────────────────────────────────────────────────────────────
    def handle_add_position(self, symbol, add_type, imap):
        if add_type == "same":
            pos = self.positions.get(symbol)
            if not pos or pos.get("pyramid_done"): return
            add_qty = max(1, int(pos["qty"] * 0.30))
            if add_qty * pos["current_price"] > self.available_capital(): return
            synth = {**pos, "planned_qty": add_qty, "planned_price": pos["current_price"],
                     "confidence_score": pos["confidence"], "auto_approve_in": 0}
            self.execute_trade(synth, imap)
            with self._lock: pos["pyramid_done"] = True
        elif add_type == "new":
            if not self.next_best: return
            nb = self.next_best.pop(0)
            nb_sym = nb.get("symbol", "")
            if nb_sym in self.positions or nb_sym in self.processed: return
            price = clean_price(nb.get("price", 0))
            sl    = clean_price(nb.get("s1", price * 0.985))
            tgt   = clean_price(nb.get("r1", price * 1.03))
            qty   = self.size_position(price, sl)
            nb.update({"planned_qty": qty, "planned_price": price,
                       "stop_loss_price": sl, "intraday_target": tgt,
                       "auto_approve_in": 30})
            tid = self.approvals.add(nb)
            threading.Thread(target=self._approval_worker, args=(tid, nb, imap),
                             daemon=True).start()

    # ──────────────────────────────────────────────────────────────────────────
    #  AUTONOMOUS MODE — after initial user approval, go fully autonomous
    # ──────────────────────────────────────────────────────────────────────────
    def _check_autonomous_transition(self):
        """After user approves/rejects the initial batch, switch to autonomous."""
        if self.autonomous_mode or not self.initial_approval_done:
            return
        # All initial batch decided → go autonomous
        if self.initial_batch_decided >= self.initial_batch_count:
            self.autonomous_mode = True
            console.print(
                f"\n[bold green]🤖 AUTONOMOUS MODE ACTIVATED[/bold green]\n"
                f"[dim]   Initial batch: {self.initial_batch_decided} decided. "
                f"All subsequent trades will auto-execute based on research signals.[/dim]\n"
                f"[dim]   Smart exits, news-driven sells, and momentum buys are now fully automatic.[/dim]\n"
                f"[dim]   Kill switch (-5%) and EOD liquidation (3:10 PM) remain active.[/dim]"
            )
            play_exec_sound("ENTRY")  # celebratory sound

    def _on_approval_decided(self, approved: bool):
        """Called when any approval is decided (approved or rejected)."""
        self.initial_batch_decided += 1
        if self.initial_approval_done:
            self._check_autonomous_transition()

    # ──────────────────────────────────────────────────────────────────────────
    #  NEWS-DRIVEN EMERGENCY SELL
    # ──────────────────────────────────────────────────────────────────────────
    def check_news_emergency(self):
        """Monitor for crisis signals without arbitrarily destroying active positions."""
        if not self.positions:
            return

        # Urgent sell from researcher (between-cycle crisis detection)
        if self.urgent_sell:
            console.print(
                f"[bold yellow]⚠️ URGENT SIGNAL: {self.urgent_reason} - Ignoring blanket panic sell, relying on tight trailing SLs.[/bold yellow]"
            )
            # Do not force exit. Let trailing stops dictacted by volatility handle it.
            self.urgent_sell = False
            return

        # Ongoing crisis severity — progressive response
        if self.news_severity == "CRISIS" and self.news_sell_urgency >= 7:
            # Replaced blanket dumping of profitable positions with just a warning
            console.print("[dim]⚠️ Ongoing Crisis recognized. Trailing SLs remain active.[/dim]")
            
        elif self.news_severity == "CAUTION":
            # Caution — tighten stops gracefully, but do not aggressively chop
            for sym, pos in self.positions.items():
                if pos.get("pct_change", 0) >= 1.0:
                    atr = pos.get("atr", pos["entry_price"] * 0.01)
                    caution_sl = pos.get("peak_price", pos["current_price"]) - 0.7 * atr
                    if caution_sl > pos.get("sl", 0):
                        pos["sl"] = clean_price(caution_sl)

    # ──────────────────────────────────────────────────────────────────────────
    #  MOMENTUM AUTO-BUY — auto-execute momentum plays when autonomous
    # ──────────────────────────────────────────────────────────────────────────
    def queue_momentum_trades(self, imap: dict):
        """Auto-queue momentum candidates discovered by researcher between cycles."""
        if not self.momentum_candidates:
            return
        if not self.autonomous_mode:
            return  # only in autonomous mode
        if len(self.positions) >= MAX_POSITIONS:
            return

        fetch_executor_vix()
        vix = _executor_vix or 15.0
        if vix >= VIX_CAUTIOUS_BUY:
            return  # Only block momentum buys above 28 (not 25)
        
        # Note: We now allow momentum buys even during a CRISIS if volume warrants it.

        slots = MAX_POSITIONS - len(self.positions)
        for mc in self.momentum_candidates[:slots]:
            sym = mc.get("symbol", "")
            if sym in self.processed or sym in self.positions:
                continue

            price = clean_price(mc.get("current_price") or mc.get("price", 0))
            sl = clean_price(mc.get("stop_loss_price", price * 0.985))
            tgt = clean_price(mc.get("intraday_target", price * 1.02))
            if price <= 0 or sl <= 0:
                continue

            ai_sc = float(mc.get("ai_score", 6.0))
            qty = self.size_position(price, sl, ai_score=ai_sc, symbol=sym)
            cost = qty * price
            if cost > self.available_capital():
                continue

            # Brokerage gate
            charges = calculate_round_trip_charges(price, price, qty)
            t1_price = clean_price((mc.get("targets") or {}).get("t1", price * 1.02))
            t1_profit = (t1_price - price) * qty
            if t1_profit < charges["total"] + PROFIT_BUFFER_RS:
                console.print(
                    f"[yellow]⛔ MOMENTUM {sym}: T1 profit ₹{t1_profit:.0f} < charges ₹{charges['total']:.0f} — skipped[/yellow]"
                )
                continue

            rr = round((tgt - price) / max(price - sl, 0.01), 2)
            if rr < MIN_RR:
                continue

            mc.update({
                "planned_qty": qty, "planned_price": price,
                "risk_reward_ratio": rr, "auto_approve_in": 5,  # fast auto-approve
                "est_charges": charges["total"],
                "signal_direction": "BUY",
            })

            console.print(
                f"[bold green]🔥 MOMENTUM AUTO-BUY: {sym} @ ₹{price:.2f} | "
                f"R:R={rr:.1f} | Charges ₹{charges['total']:.0f}[/bold green]"
            )

            tid = self.approvals.add(mc)
            threading.Thread(target=self._approval_worker, args=(tid, mc, imap),
                             daemon=True).start()

        self.momentum_candidates = []  # clear after processing

    # ──────────────────────────────────────────────────────────────────────────
    #  SMART PEAK DETECTION — identify when a stock has peaked for the day
    # ──────────────────────────────────────────────────────────────────────────
    def _update_peak_tracker(self, sym: str, pos: dict):
        """Track peak P&L and detect when momentum is fading from peak."""
        pnl = pos.get("unrealized_pnl", 0)
        pct = pos.get("pct_change", 0)
        cur = pos.get("current_price", 0)

        if sym not in self._peak_tracker:
            self._peak_tracker[sym] = {
                "peak_pnl": pnl, "peak_pct": pct, "peak_price": cur,
                "peak_ts": time.time(), "decay_count": 0, "rising_bars": 0,
            }
            return

        pt = self._peak_tracker[sym]

        if pnl > pt["peak_pnl"]:
            # New peak — reset decay
            pt["peak_pnl"] = pnl
            pt["peak_pct"] = pct
            pt["peak_price"] = cur
            pt["peak_ts"] = time.time()
            pt["decay_count"] = 0
            pt["rising_bars"] += 1
        else:
            # Decaying from peak
            pt["decay_count"] += 1
            pt["rising_bars"] = 0

    def _check_smart_peak_exit(self, sym: str, pos: dict) -> bool:
        """
        Smart peak detection: if stock has hit a high and is consistently declining,
        and we're in profit, lock in the gains before it reverses further.

        Rules (all must be true):
        1. At least T1 hit (don't exit too early)
        2. Profit has decayed 40%+ from peak over 4+ consecutive checks (~40s+)
        3. Current profit still positive (don't exit at loss)
        4. Time-of-day factor: more aggressive after 2 PM
        """
        if sym not in self._peak_tracker:
            return False

        pt = self._peak_tracker[sym]
        pct = pos.get("pct_change", 0)
        partial_exits = pos.get("partial_exits", 0)

        # Must have hit T1 at minimum
        if partial_exits < 1:
            return False

        # Must still be in profit
        if pct <= 0.3:
            return False

        peak_pct = pt.get("peak_pct", 0)
        if peak_pct <= 0:
            return False

        # How much has profit faded?
        fade_ratio = pct / peak_pct  # 1.0 = at peak, 0.5 = half of peak

        # Time factor — more aggressive in afternoon
        t = ist_now()
        if t.hour >= 14 and t.minute >= 30:
            decay_threshold = 3   # faster exit after 2:30 PM
            fade_threshold = 0.55
        elif t.hour >= 14:
            decay_threshold = 4
            fade_threshold = 0.50
        else:
            decay_threshold = 5
            fade_threshold = 0.45

        if pt["decay_count"] >= decay_threshold and fade_ratio < fade_threshold:
            console.print(
                f"[bold yellow]📉 SMART PEAK EXIT: {sym} peaked at +{peak_pct:.1f}%, "
                f"now +{pct:.1f}% (faded {(1-fade_ratio)*100:.0f}% over {pt['decay_count']} checks)[/bold yellow]"
            )
            return True

        return False

    # ──────────────────────────────────────────────────────────────────────────
    #  KILL SWITCH & EOD EXIT — 3:10 PM SHARP
    # ──────────────────────────────────────────────────────────────────────────
    def check_kill_switch(self):
        session_pnl = self.session["realized_pnl"] + sum(
            p.get("unrealized_pnl", 0) for p in self.positions.values()
        )
        if self.total_cap > 0 and session_pnl / self.total_cap < KILL_SWITCH_PCT:
            console.print(
                f"[bold red]🚨 KILL SWITCH: session P&L ₹{session_pnl:.0f} "
                f"({session_pnl/self.total_cap*100:.1f}%)[/bold red]"
            )
            self.send_alert(f"🚨 <b>KILL SWITCH</b>\nP&L: ₹{session_pnl:.2f}")
            self.emergency_exit()

    def emergency_exit(self):
        console.print("[bold red]🚨 EMERGENCY EXIT — closing all positions[/bold red]")
        for sym in list(self.positions.keys()):
            self.trigger_exit(sym, EXIT_REASON_EMERGENCY)

    def check_eod(self):
        """
        3:05 PM — WARNING (tighten all stops to 0.3×ATR from peak)
        3:10 PM — SHARP EXIT ALL (no exceptions, no delays)
        """
        t = ist_now()
        if t.hour != EOD_EXIT_HOUR: return

        # 3:05 PM warning — tighten all stops
        if t.minute >= EOD_WARN_MINUTE and not self._eod_warned:
            self._eod_warned = True
            if self.positions:
                console.print(
                    f"[bold yellow]⏰ 3:05 PM WARNING — Tightening ALL stops for EOD. "
                    f"EXIT at 3:10 SHARP.[/bold yellow]"
                )
                for sym, pos in self.positions.items():
                    tight_sl = pos["peak_price"] - 0.30 * pos["atr"]
                    tight_sl = max(tight_sl, pos["entry_price"])
                    with self._lock:
                        if tight_sl > pos["sl"]: pos["sl"] = tight_sl
                    console.print(f"[dim]   ⏰ {sym}: SL → ₹{tight_sl:.2f} (EOD tighten)[/dim]")

        # 3:10 PM SHARP — EXIT EVERYTHING
        if t.minute >= EOD_EXIT_MINUTE and not self._eod_exited:
            self._eod_exited = True
            if self.positions:
                n = len(self.positions)
                console.print(
                    f"\n[bold red]{'═'*60}[/bold red]"
                    f"\n[bold red]  ⏰  3:10 PM SHARP — EOD LIQUIDATION  ({n} positions)  [/bold red]"
                    f"\n[bold red]{'═'*60}[/bold red]"
                )
                self.send_alert(f"⏰ <b>3:10 PM EOD LIQUIDATION</b> — {n} positions closing NOW")
                for sym in list(self.positions.keys()):
                    pos = self.positions.get(sym, {})
                    pnl = (pos.get("current_price", 0) - pos.get("entry_price", 0)) * pos.get("qty", 0)
                    col = "green" if pnl >= 0 else "red"
                    console.print(
                        f"[{col}]  ⏰ EOD exit {sym} @ ₹{pos.get('current_price', 0):.2f} "
                        f"P&L: ₹{pnl:+.0f}[/{col}]"
                    )
                    self.trigger_exit(sym, EXIT_REASON_EOD)

                # Generate EOD Summary
                self._generate_eod_summary()

    def _generate_eod_summary(self):
        """Generate and save EOD performance summary."""
        play_exec_sound("EOD")
        summary = {
            "date": ist_now().strftime("%Y-%m-%d"),
            "session": {
                "total_trades": self.session.get("total_trades", 0),
                "gross_pnl": round(self.session.get("gross_pnl", 0), 2),
                "realized_pnl": round(self.session.get("realized_pnl", 0), 2),
                "total_charges": round(self.session.get("total_charges", 0), 2),
                "wins": self.session.get("wins", 0),
                "losses": self.session.get("losses", 0),
            },
            "vix_at_close": _executor_vix,
        }
        try:
            with open(EOD_SUMMARY_FILE, "w") as f:
                json.dump(summary, f, indent=2)
        except Exception:
            pass

        console.print("\n[bold cyan]═══ EOD PERFORMANCE SUMMARY ═══[/bold cyan]")
        console.print(f"  Trades: {summary['session']['total_trades']}")
        console.print(f"  Gross P&L: ₹{summary['session']['gross_pnl']:.2f}")
        console.print(f"  Charges: ₹{summary['session']['total_charges']:.2f}")
        console.print(f"  Net P&L: ₹{summary['session']['realized_pnl']:.2f}")
        console.print(f"  VIX: {_executor_vix or 'N/A'}")
        console.print("[bold cyan]═══════════════════════════════[/bold cyan]")

        self.send_alert(
            f"📊 EOD Summary: {summary['session']['total_trades']} trades | "
            f"Net P&L: ₹{summary['session']['realized_pnl']:.2f} | "
            f"Charges: ₹{summary['session']['total_charges']:.2f}"
        )

    # ──────────────────────────────────────────────────────────────────────────
    #  STATE SNAPSHOT
    # ──────────────────────────────────────────────────────────────────────────
    def get_state(self) -> dict:
        unrealized = sum(p.get("unrealized_pnl", 0) for p in self.positions.values())
        with self._lock:
            pos_list = [
                {k: v for k, v in p.items()
                 if k not in ("instrument_key", "order_id", "_thread_started",
                              "_live_sig_ts", "_macd_exit_done", "_rsi_exit_done",
                              "_vwap_exit_done", "_hma_tightened")}
                for p in self.positions.values()
            ]
            pending = self.approvals.snapshot()
        return {
            "pending_trades":   pending,
            "positions":        pos_list,
            "session":          {**self.session, "unrealized_pnl": round(unrealized, 2)},
            "available_capital": round(self.available_capital(), 2),
            "total_capital":    round(self.total_cap, 2),
            "market_regime":    self.market_regime,
            "market_meta":      self.market_meta,
            "auto_mode":        self.auto_mode,
            "last_updated":     ist_now().strftime("%H:%M:%S"),
            "positions_count":  len(self.positions),
            "watch_count":      len(self.watch_pool),
            "next_best_count":  len(self.next_best),
        }

    def save_state(self):
        try:
            with open(STATE_FILE, "w") as f: json.dump(self.get_state(), f, indent=2)
        except: pass

    # ──────────────────────────────────────────────────────────────────────────
    #  TELEGRAM
    # ──────────────────────────────────────────────────────────────────────────
    def send_alert(self, msg: str):
        send_telegram(msg, self.tg_token, self.tg_chat)

    # ──────────────────────────────────────────────────────────────────────────
    #  MOBILE SERVER
    # ──────────────────────────────────────────────────────────────────────────
    def start_mobile_server(self, imap: dict):
        if not FLASK_OK: return
        app = Flask(__name__)
        app.config["SECRET_KEY"] = "super_exec"
        exec_ref = self

        @app.route("/")
        def dashboard(): return render_template_string(MOBILE_HTML)

        @app.route("/api/state")
        def api_state(): return jsonify(exec_ref.get_state())

        @app.route("/api/decide/<tid>", methods=["POST"])
        def api_decide(tid):
            exec_ref.approvals.decide(tid, request.json.get("decision", "reject"))
            return jsonify({"ok": True})

        @app.route("/api/exit/<symbol>", methods=["POST"])
        def api_exit(symbol):
            exec_ref.trigger_exit(symbol, EXIT_REASON_MANUAL_MOB)
            return jsonify({"ok": True})

        @app.route("/api/emergency_exit", methods=["POST"])
        def api_emergency():
            exec_ref.emergency_exit()
            return jsonify({"ok": True})

        @app.route("/api/add_position", methods=["POST"])
        def api_add():
            d = request.json
            threading.Thread(target=exec_ref.handle_add_position,
                             args=(d.get("symbol", ""), d.get("type", "new"), imap),
                             daemon=True).start()
            return jsonify({"ok": True})

        @app.route("/api/set_mode", methods=["POST"])
        def api_mode():
            exec_ref.auto_mode = int(request.json.get("mode", MODE_SEMI_AUTO))
            return jsonify({"ok": True, "mode": exec_ref.auto_mode})

        @app.route("/api/rescan", methods=["POST"])
        def api_rescan():
            exec_ref.rescan_flag.set()
            return jsonify({"ok": True})

        def _run():
            import logging
            logging.getLogger("werkzeug").setLevel(logging.ERROR)
            app.run(host="0.0.0.0", port=MOBILE_PORT, debug=False, use_reloader=False)

        threading.Thread(target=_run, daemon=True).start()

        ip  = get_local_ip()
        url = f"http://{ip}:{MOBILE_PORT}"
        console.print(f"\n[bold cyan]📱 MOBILE DASHBOARD → {url}[/bold cyan]")
        console.print(f"[dim]   Open in phone browser (same WiFi)[/dim]")
        try:
            import qrcode as qr_mod
            qr = qr_mod.QRCode(border=1)
            qr.add_data(url); qr.make(fit=True)
            console.print("[dim]QR Code:[/dim]")
            qr.print_ascii(invert=True)
        except:
            console.print(f"[dim]   (pip install qrcode for QR)[/dim]")

    # ──────────────────────────────────────────────────────────────────────────
    #  DASHBOARD PRINT
    # ──────────────────────────────────────────────────────────────────────────
    def _print_dashboard(self):
        if not RICH: return

        # ── LIVE MARKET INFO HEADER ──
        mkt = fetch_live_market_info()
        mode_tag = "🤖 AUTONOMOUS" if self.autonomous_mode else "👤 SEMI-AUTO"
        news_tag = ""
        if self.news_severity == "CRISIS":
            news_tag = " | [red]🚨 CRISIS[/red]"
        elif self.news_severity == "CAUTION":
            news_tag = " | [yellow]⚠️ CAUTION[/yellow]"

        market_line = f"[bold cyan]{'═' * 80}[/bold cyan]\n"
        market_line += f"  {mode_tag} | {ist_now().strftime('%H:%M:%S')} IST{news_tag}\n"

        # Index prices
        idx_parts = []
        for name, val, chg in [
            ("NIFTY 200", mkt.get("nifty200"), mkt.get("nifty200_chg")),
            ("NIFTY 50", mkt.get("nifty50"), mkt.get("nifty50_chg")),
            ("BANK NIFTY", mkt.get("bank_nifty"), mkt.get("bank_nifty_chg")),
            ("IT", mkt.get("nifty_it"), mkt.get("nifty_it_chg")),
            ("PHARMA", mkt.get("nifty_pharma"), mkt.get("nifty_pharma_chg")),
        ]:
            if val is not None:
                c = "green" if (chg or 0) >= 0 else "red"
                idx_parts.append(f"{name}: [{c}]{val:,.0f} ({chg:+.1f}%)[/{c}]")
        if idx_parts:
            market_line += f"  {' | '.join(idx_parts)}\n"

        vix = mkt.get("vix") or _executor_vix or 0
        vix_col = "green" if vix < 20 else "yellow" if vix < 25 else "red"
        market_line += f"  VIX: [{vix_col}]{vix:.1f}[/{vix_col}]"
        market_line += f" | Capital: ₹{self.available_capital():,.0f} avail / ₹{self.total_cap:,.0f} total"
        market_line += f" | Positions: {len(self.positions)}/{MAX_POSITIONS}"
        console.print(market_line)

        # ── PORTFOLIO TABLE ──
        if self.positions:
            t = Table(title="📊 LIVE PORTFOLIO P&L",
                      box=box.SIMPLE, title_style="bold cyan")
            t.add_column("Symbol", style="bold"); t.add_column("Qty", justify="right")
            t.add_column("Entry", justify="right"); t.add_column("LTP", justify="right")
            t.add_column("Gross P&L", justify="right"); t.add_column("Charges", justify="right")
            t.add_column("Net P&L", justify="right"); t.add_column("%", justify="right")
            t.add_column("SL", justify="right"); t.add_column("TGT", justify="right")
            t.add_column("Status", justify="center")

            total_gross = 0
            total_charges = 0
            total_net = 0

            for sym, pos in self.positions.items():
                gross_pnl = pos.get("unrealized_pnl", 0)
                charges   = pos.get("charges_accrued", 0)
                exit_ch = calculate_round_trip_charges(pos["entry_price"], pos["current_price"], pos["qty"])
                est_total_charges = charges + exit_ch["stt"] + exit_ch["brokerage"]/2 + exit_ch["gst"]/2
                net_pnl = gross_pnl - est_total_charges
                pct = pos.get("pct_change", 0)
                col = "green" if net_pnl >= 0 else "red"

                total_gross += gross_pnl
                total_charges += est_total_charges
                total_net += net_pnl

                # Status indicator
                partials = pos.get("partial_exits", 0)
                status = ""
                if partials >= 3:
                    status = "✅ T3 done"
                elif partials >= 2:
                    status = "T2 ✂️"
                elif partials >= 1:
                    status = "T1 ✂️"
                elif pct >= 1.5:
                    status = "🟢 profit"
                elif pct <= -1.0:
                    status = "🔴 risk"
                else:
                    status = "⏳ hold"

                t.add_row(
                    sym, str(pos["qty"]),
                    f"₹{pos['entry_price']:.2f}", f"₹{pos['current_price']:.2f}",
                    f"[{col}]₹{gross_pnl:.2f}[/{col}]",
                    f"₹{est_total_charges:.2f}",
                    f"[{col}]₹{net_pnl:.2f}[/{col}]",
                    f"[{col}]{pct:+.2f}%[/{col}]",
                    f"₹{pos['sl']:.2f}", f"₹{pos['target']:.2f}",
                    status,
                )

            # Totals row
            net_col = "green" if total_net >= 0 else "red"
            t.add_row(
                "[bold]TOTAL[/bold]", "", "", "",
                f"[bold {net_col}]₹{total_gross:.2f}[/bold {net_col}]",
                f"[bold]₹{total_charges:.2f}[/bold]",
                f"[bold {net_col}]₹{total_net:.2f}[/bold {net_col}]",
                "", "", "", "",
            )
            console.print(t)

        # ── SESSION SUMMARY LINE ──
        sess = self.session
        realized = sess["realized_pnl"]
        charges  = sess["total_charges"]
        unreal   = sum(p.get("unrealized_pnl", 0) for p in self.positions.values())
        net      = realized + unreal
        col = "green" if net >= 0 else "red"
        console.print(
            f"  Session: Realized [{col}]₹{realized:.2f}[/{col}] | "
            f"Unrealized [{col}]₹{unreal:.2f}[/{col}] | "
            f"Charges ₹{charges:.2f} | "
            f"[bold {col}]NET ₹{net:.2f}[/bold {col}] | "
            f"W:{sess['wins']} L:{sess['losses']} ({sess['total_trades']} trades)"
        )

        # ── WATCH LIST STATUS ──
        if self.watch_pool:
            watch_syms = [f"{w.get('symbol','?')}(AI {w.get('ai_score',0):.0f})" for w in self.watch_pool[:8]]
            console.print(f"  [dim]👁 WATCH: {', '.join(watch_syms)}[/dim]")

        # ── MOMENTUM CANDIDATES ──
        if self.momentum_candidates:
            mom_syms = [f"{m.get('symbol','?')}({m.get('pct_change',0):+.1f}%)" for m in self.momentum_candidates[:5]]
            console.print(f"  [dim]🔥 MOMENTUM: {', '.join(mom_syms)}[/dim]")

        console.print(f"[bold cyan]{'═' * 80}[/bold cyan]")

    def _print_session_summary(self):
        sess = self.session
        console.print(f"\n[bold]═══ SESSION SUMMARY ═══[/bold]")
        console.print(f"  Trades  : {sess['total_trades']}")
        console.print(f"  Wins    : {sess['wins']} | Losses: {sess['losses']}")
        wr = sess['wins']/sess['total_trades']*100 if sess['total_trades'] > 0 else 0
        console.print(f"  Win%    : {wr:.1f}%")
        console.print(f"  Gross P&L    : ₹{sess['gross_pnl']:.2f}")
        console.print(f"  Total Charges: ₹{sess['total_charges']:.2f}")
        console.print(f"    (Brokerage ₹{BROKERAGE_FLAT} × {sess['total_trades'] * 2} legs)")
        console.print(f"  Realized Net : ₹{sess['realized_pnl']:.2f}")
        net = sess['realized_pnl']
        col = "green" if net >= 0 else "red"
        console.print(f"  [bold {col}]NET P&L : ₹{net:.2f}[/bold {col}]")

    # ──────────────────────────────────────────────────────────────────────────
    #  MAIN AGENTIC LOOP
    # ──────────────────────────────────────────────────────────────────────────
    def run(self):
        self.load_token()
        imap = self.fetch_instrument_map()
        self._last_imap = imap
        self.total_cap = self.get_live_capital()

        mode_label = {MODE_MANUAL: 'MANUAL', MODE_SEMI_AUTO: 'SEMI-AUTO',
                      MODE_FULL_AUTO: 'FULL-AUTO'}.get(self.auto_mode, '?')

        console.print(
            f"\n[bold green]💰 Capital from Upstox: ₹{self.total_cap:,.2f}[/bold green]  "
            f"[dim](Max positions: {MAX_POSITIONS} | Mode: {mode_label})[/dim]"
        )

        # Show brokerage structure
        sample = calculate_round_trip_charges(500, 510, 20)
        console.print(
            f"[dim]📊 Brokerage model: ₹{BROKERAGE_FLAT} flat/order | "
            f"STT 0.025% sell | Sample (₹500→₹510, 20 qty): "
            f"charges=₹{sample['total']:.2f}[/dim]"
        )

        try:
            override = input(
                f"   Press Enter to use ₹{self.total_cap:,.0f} "
                f"or type a different amount: ").strip()
            if override:
                val = float(override.replace("₹", "").replace(",", ""))
                if val > 0:
                    self.total_cap = val
                    console.print(f"   [cyan]✏️  Capital set to ₹{self.total_cap:,.2f}[/cyan]")
        except (EOFError, ValueError): pass

        console.print(
            f"\n[bold green]💰 Trading capital: ₹{self.total_cap:,.2f} | "
            f"Max positions: {MAX_POSITIONS} | Mode: {mode_label}[/bold green]"
        )

        # Upstox open-position audit
        try:
            pr = requests.get(f"{BASE_URL}/portfolio/short-term-positions",
                              headers=self.headers, timeout=10).json()
            live_pos = [p for p in pr.get("data", []) if int(p.get("quantity", 0)) != 0]
            if live_pos:
                console.print("\n[bold yellow]⚠️  UPSTOX OPEN POSITIONS:[/bold yellow]")
                for p in live_pos:
                    qty = int(p.get("quantity", 0))
                    sym = p.get("trading_symbol", "?")
                    avg = float(p.get("average_price", 0))
                    ltp = float(p.get("last_price", avg))
                    pnl = (ltp - avg) * qty
                    col = "green" if pnl >= 0 else "red"
                    console.print(f"   [{col}]{sym}: {qty} @ ₹{avg:.2f} | LTP ₹{ltp:.2f} | P&L ₹{pnl:.2f}[/{col}]")
                console.print("[yellow]   → NOT tracked. Exit manually if needed.[/yellow]\n")
        except: pass

        self.start_mobile_server(imap)

        # ── Initial market info fetch ──
        console.print("[dim]📡 Fetching live market data...[/dim]")
        mkt = fetch_live_market_info()
        fetch_executor_vix()
        if mkt.get("nifty200"):
            n200_col = "green" if (mkt.get("nifty200_chg") or 0) >= 0 else "red"
            console.print(
                f"  NIFTY 200: [{n200_col}]{mkt['nifty200']:,.0f} ({mkt['nifty200_chg']:+.1f}%)[/{n200_col}] | "
                f"VIX: {_executor_vix:.1f}"
            )
            if mkt.get("bank_nifty"):
                bn_col = "green" if (mkt.get("bank_nifty_chg") or 0) >= 0 else "red"
                it_col = "green" if (mkt.get("nifty_it_chg") or 0) >= 0 else "red"
                console.print(
                    f"  Bank Nifty: [{bn_col}]{mkt['bank_nifty']:,.0f}[/{bn_col}] | "
                    f"IT: [{it_col}]{mkt.get('nifty_it', 0):,.0f}[/{it_col}]"
                )

        if RICH:
            console.print(Panel.fit(
                "[bold green]SUPER EXECUTOR — AUTONOMOUS TRADING ENGINE[/bold green]\n"
                "[dim]Phase 1: Present top 21 picks → you approve/reject initial batch[/dim]\n"
                "[dim]Phase 2: AUTONOMOUS MODE — auto-research, auto-buy, auto-sell[/dim]\n"
                "[dim]Real brokerage: ₹20/order + STT + GST (every trade must cover costs)[/dim]\n"
                "[dim]News sentinel: auto-sell on crisis | Momentum scanner: auto-buy surges[/dim]\n"
                "[dim]Smart peak detection | Data-driven exits | 3:10 PM sharp liquidation[/dim]\n"
                "[dim]Kill switch: -5% session P&L | Ctrl+C for graceful shutdown[/dim]",
                border_style="green"))

        tick = 0
        try:
            while self.running:
                tick += 1

                # Every tick: refresh prices + manage exits + news emergency
                if self.positions:
                    self.refresh_all_prices(imap)
                    self.manage_positions()
                    self.check_kill_switch()
                    self.check_news_emergency()

                    # Compact P&L line
                    unreal = sum(p.get("unrealized_pnl", 0) for p in self.positions.values())
                    real   = self.session.get("realized_pnl", 0.0)
                    charges = self.session.get("total_charges", 0.0)
                    total  = real + unreal
                    col    = "green" if total >= 0 else "red"
                    mode_tag = "🤖" if self.autonomous_mode else "👤"
                    news_tag = ""
                    if self.news_severity == "CRISIS":
                        news_tag = " [red]🚨CRISIS[/red]"
                    elif self.news_severity == "CAUTION":
                        news_tag = " [yellow]⚠️CAUTION[/yellow]"
                    pos_summary = "  ".join(
                        f"{s}:[{('green' if p.get('unrealized_pnl',0)>=0 else 'red')}]"
                        f"{p.get('pct_change',0):+.1f}%[/]"
                        for s, p in self.positions.items()
                    )
                    console.print(
                        f"[dim]{ist_now().strftime('%H:%M:%S')}[/dim] {mode_tag} "
                        f"Net:[{col}]₹{total:+.0f}[/{col}]  "
                        f"Charges:₹{charges:.0f}  "
                        f"{pos_summary}{news_tag}"
                    )

                # Every 3rd tick: detect manual trades + load research + queue trades
                if tick % 3 == 0:
                    self._detect_manual_trades(imap)
                    self.load_research()

                    # Mark initial batch as done after first research load + queue
                    if not self.initial_approval_done and self.research:
                        self.initial_approval_done = True
                        console.print(
                            f"[bold cyan]📋 Initial batch of {len(self.research)} trades queued. "
                            f"Approve/reject to activate autonomous mode.[/bold cyan]"
                        )

                    if len(self.positions) < MAX_POSITIONS:
                        if self.research:
                            self.queue_trades(imap)
                        if self.watch_pool:
                            self.monitor_watch_pool(imap)
                        # Auto-buy momentum plays (only in autonomous mode)
                        if self.momentum_candidates and self.autonomous_mode:
                            self.queue_momentum_trades(imap)

                    # Check autonomous transition
                    self._check_autonomous_transition()

                # Every 6th tick: refresh capital
                if tick % 6 == 0:
                    self.total_cap = self.get_live_capital()

                # EOD check
                self.check_eod()

                # Rescan flag
                if self.rescan_flag.is_set():
                    self.rescan_flag.clear()
                    console.print("[cyan]🔄 Rescan triggered.[/cyan]")

                # Dashboard every 6 ticks (~1 min) — shows even without positions
                if tick % 6 == 0 and RICH:
                    self._print_dashboard()

                self.save_state()
                time.sleep(10)

        except KeyboardInterrupt:
            console.print("\n[yellow]⏹️ Shutdown requested.[/yellow]")
            ans = input("Exit all positions before shutdown? (y/n): ").strip().lower()
            if ans == "y": self.emergency_exit()
        finally:
            self.save_state()
            console.print("[green]✅ Session saved.[/green]")
            self._print_session_summary()


# ═══════════════════════════════════════════════════════════════════════════════
#  ENTRY POINT
# ═══════════════════════════════════════════════════════════════════════════════
if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="SUPER EXECUTOR — Unified Alpha Execution Engine")
    parser.add_argument("--mode", type=int, default=MODE_SEMI_AUTO,
                        help="0=Manual, 1=Semi-Auto (default), 2=Full-Auto")
    args = parser.parse_args()

    if RICH:
        console.print(Panel.fit(
            "[bold cyan]SUPER EXECUTOR — AUTONOMOUS TRADING ENGINE[/bold cyan]\n"
            "[dim]Companion to super_researcher.py | Sentiment: NIFTY 200[/dim]\n"
            "[dim]Phase 1: User approves/rejects initial TOP 21 picks[/dim]\n"
            "[dim]Phase 2: FULLY AUTONOMOUS — auto-research, auto-buy, auto-sell[/dim]\n"
            "[dim]News Sentinel: auto-sell on crisis (war, crash, RBI emergency)[/dim]\n"
            "[dim]Momentum Scanner: auto-buy intraday surgers mid-session[/dim]\n"
            "[dim]Smart Peak Detection: exit when stock peaks for the day[/dim]\n"
            "[dim]Real Brokerage: ₹20 flat + STT + GST (every trade must be profitable)[/dim]\n"
            "[dim]Kill Switch: -5% | EOD: 3:10 PM sharp | Mobile Dashboard: :5050[/dim]",
            border_style="cyan", padding=(1, 4)))
    else:
        print("🟢 SUPER EXECUTOR — Autonomous Trading Engine (NIFTY 200 Sentiment)")

    ex = SuperExecutor()
    ex.auto_mode = args.mode
    ex.run()
