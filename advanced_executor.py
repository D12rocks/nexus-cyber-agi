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
import pandas as pd
import numpy as np
import yfinance as yf
from datetime import datetime, timedelta, timezone
from collections import defaultdict
from dotenv import load_dotenv

# ═══════════════════════════════════════════════════════════════════════
#  NEXUS ALPHA EXECUTOR v5.3 — AGENTIC PORTFOLIO ENGINE
#  Mobile Dashboard | Multi-Stock Portfolio | 3-Mode Autonomy
#  Pyramid Adds | Partial Exits | ATR Trailing | Auto-Learning
#  Flask Web Server for Phone Control | Telegram Alerts
# ═══════════════════════════════════════════════════════════════════════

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

# ═══════════════════════════════════════════════════════════════════════
#  CONSTANTS
# ═══════════════════════════════════════════════════════════════════════
BASE_URL           = "https://api.upstox.com/v2"
REPORT_FILE        = "nutana_alpha_report.json"
TOKEN_FILE         = "access_token.txt"
STATE_FILE         = "nexus_state.json"        # GUI reads this
TRADE_HISTORY_FILE = "nexus_trade_history.json"
TRADE_JOURNAL_CSV  = "nexus_journal.csv"
MOBILE_PORT        = 5050

RISK_PER_TRADE_PCT   = 0.02   # 2% of capital at risk per trade (base)
MAX_CAPITAL_PER_STOCK= 0.20   # max 20% of capital in single stock
MAX_POSITIONS        = 7      # max concurrent open positions
MIN_QTY              = 1
BROKERAGE_PCT        = 0.0003 # 0.03% per side (Upstox approximation)
EOD_EXIT_HOUR        = 15     # 3 PM IST
EOD_EXIT_MINUTE      = 10     # SHARP 3:10 PM — ALL positions liquidated
KILL_SWITCH_PCT      = -0.05  # -5% session P&L triggers full exit
PYRAMID_TRIGGER_PCT  = 2.0    # stock up 2% → offer pyramid add
QUICK_LOCK_PCT       = 1.5    # lock in 20% of position at +1.5% (safety net before trailing)
PARTIAL1_PCT         = 3.0    # exit 25% at +3% (Gemini T1 price used first)
PARTIAL2_PCT         = 6.0    # exit another 25% at +6%
PARTIAL3_PCT         = 10.0   # exit another 25% at +10%
TRAILING_ACTIVATE    = 3.0    # trailing stop activates only after +3% gain
TRAILING_ATR_MULT    = 1.5    # trail = peak - 1.5×ATR
BREAKEVEN_TRIGGER    = 4.0    # move SL to breakeven only after +4% gain (AND T1 hit)
MIN_RR               = 1.3    # hard floor — never queue trade with R:R below this
PER_STOCK_STOP_LOSS  = 150.0  # hard ₹ absolute loss per stock → force exit

# ── Multi-Strategy Profit Maximisation (v5.3) ────────────────────────
# AI Score → dynamic risk sizing
AI_RISK_MAP = {9.0: 0.030, 8.0: 0.025, 7.0: 0.020, 6.0: 0.015}  # ai→risk%
# Live indicator exit signals (all require partial_exits >= 1 first)
RSI_OVERBOUGHT_EXIT  = 78     # RSI(5m) > 78 after T1 → take 33% off
VWAP_BREAK_THRESHOLD = 0.003  # price 0.3% below VWAP after T1 → exit 50%
HMA_BREAK_TIGHTEN    = True   # price below HMA(20) after T1 → tighten SL 0.4×ATR
SUPERTREND_FLIP_EXIT = True   # SuperTrend flips DOWN → full exit immediately
MACD_CROSS_EXIT      = True   # MACD crosses below signal after T1 → exit 50%
ROTATE_ON_EXHAUST    = True   # volume dies → sell AND offer next WATCH stock
ROTATE_PROMPT_SECS   = 30     # seconds user has to pick rotate option
LIVE_IND_CHECK_SECS  = 180    # check live indicators every 3 min per position

# Approval modes
MODE_MANUAL    = 0   # all trades require mobile/terminal approval
MODE_SEMI_AUTO = 1   # confidence >= 0.82 auto-approves after 45s countdown
MODE_FULL_AUTO = 2   # all trades auto-execute (aggressive)

# ═══════════════════════════════════════════════════════════════════════
#  MOBILE HTML DASHBOARD
# ═══════════════════════════════════════════════════════════════════════
MOBILE_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1">
<title>NEXUS ALPHA</title>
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
</style>
</head>
<body>
<div class="hdr">
  <div>
    <div class="logo">⚡ NEXUS ALPHA</div>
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

<!-- APPROVAL TAB -->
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

<!-- POSITIONS TAB -->
<div id="t-pos" style="display:none">
  <div class="sec" id="pos-c">
    <div class="empty"><div class="empty-ico">📊</div><div>No active positions</div></div>
  </div>
</div>

<!-- STATS TAB -->
<div id="t-stats" style="display:none">
  <div class="sec">
    <div class="stat-grid">
      <div class="stat-card"><div class="stat-val pnl-pos" id="s-rpnl">₹0</div><div class="stat-lbl">Realized P&L</div></div>
      <div class="stat-card"><div class="stat-val" id="s-upnl">₹0</div><div class="stat-lbl">Unrealized</div></div>
      <div class="stat-card"><div class="stat-val" id="s-trades">0</div><div class="stat-lbl">Trades Today</div></div>
      <div class="stat-card"><div class="stat-val" id="s-wr">0%</div><div class="stat-lbl">Win Rate</div></div>
      <div class="stat-card"><div class="stat-val" id="s-cap">₹0</div><div class="stat-lbl">Available Capital</div></div>
      <div class="stat-card"><div class="stat-val" id="s-open">0</div><div class="stat-lbl">Open Positions</div></div>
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

<!-- ADD MODAL -->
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
    document.getElementById('t-'+['appr','pos','stats'][i]).style.display=t==['appr','pos','stats'][i]?'':'none';
    document.querySelectorAll('.tab')[i].classList.toggle('act',t==['appr','pos','stats'][i]);
  });
}

async function fetchState(){
  try{
    const r=await fetch('/api/state');S=await r.json();render(S);
    document.getElementById('lu').textContent=new Date().toLocaleTimeString();
  }catch(e){}
}

function render(s){
  const tot=(s.session?.realized_pnl||0)+(s.session?.unrealized_pnl||0);
  const pe=document.getElementById('spnl');
  pe.textContent='₹'+tot.toFixed(2);pe.className='pnl '+(tot>=0?'pnl-p':'pnl-n');

  const pd=s.pending_trades||[],ps=s.positions||[];
  document.getElementById('ac').textContent=pd.length?`(${pd.length})`:'';
  document.getElementById('pc').textContent=`(${ps.length})`;

  renderAppr(pd);renderPos(ps);renderStats(s);
  // sync mode buttons
  const m=s.auto_mode||0;
  [0,1,2].forEach(i=>document.getElementById('m'+i).classList.toggle('active',i===m));
}

function renderAppr(trades){
  const c=document.getElementById('appr-c');
  if(!trades.length){c.innerHTML='<div class="empty"><div class="empty-ico">🔍</div><div>Scanning for opportunities…</div><div style="font-size:11px;margin-top:6px;color:var(--dim)">High-conviction setups only</div></div>';return;}
  c.innerHTML=trades.map(t=>{
    const cf=t.confidence_score||0;
    const cc=cf>=.75?'ch':cf>=.55?'cm':'cl';
    const rr=t.risk_reward_ratio||0;
    const rrc=rr>=2?'var(--grn)':'var(--yel)';
    const cap=((t.planned_qty||0)*(t.price||0)).toFixed(0);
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
    const pnl=p.unrealized_pnl||0;
    const pc=p.pct_change||0;
    const prog=Math.max(0,Math.min(100,p.target_progress||0));
    const pgc=pnl>=0?'var(--grn)':'var(--red)';
    return `<div class="card pos-card${pnl<0?' lose':''}">
      <div class="card-hdr">
        <div><div class="sym">${p.symbol}</div>
          <div style="font-size:11px;color:var(--dim)">Qty:${p.qty} @ ₹${(p.entry_price||0).toFixed(2)} | ${p.partial_exits||0} exits done</div></div>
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
  document.getElementById('s-rpnl').textContent='₹'+rp.toFixed(2);
  document.getElementById('s-rpnl').className='stat-val '+(rp>=0?'pnl-pos':'pnl-neg');
  document.getElementById('s-upnl').textContent='₹'+up.toFixed(2);
  document.getElementById('s-upnl').className='stat-val '+(up>=0?'pnl-pos':'pnl-neg');
  document.getElementById('s-trades').textContent=sess.total_trades||0;
  const wr=sess.total_trades>0?((sess.wins||0)/sess.total_trades*100).toFixed(0):0;
  document.getElementById('s-wr').textContent=wr+'%';
  document.getElementById('s-cap').textContent='₹'+(s.available_capital||0).toFixed(0);
  document.getElementById('s-open').textContent=(s.positions||[]).length;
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

# ═══════════════════════════════════════════════════════════════════════
#  APPROVAL MANAGER — thread-safe trade approval queue
# ═══════════════════════════════════════════════════════════════════════
class ApprovalManager:
    def __init__(self):
        self._lock     = threading.Lock()
        self.pending   = {}    # trade_id -> trade_dict (enriched with auto_approve_in)
        self._decisions = {}   # trade_id -> "approve"/"reject"
        self._events   = {}    # trade_id -> threading.Event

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

# ═══════════════════════════════════════════════════════════════════════
#  TERMINAL KEYPRESS — single key (no Enter needed)
# ═══════════════════════════════════════════════════════════════════════
_terminal_input_lock = threading.Lock()   # only one approval owns terminal at a time

def _getch_until(stop_event: threading.Event, timeout: float) -> str:
    """
    Read a single keypress (y/n) from the terminal — no Enter required.
    Returns the char pressed, or '' on timeout / stop_event set.
    Thread-safe: acquires _terminal_input_lock so concurrent approvals don't clash.
    Falls back to regular input() if stdin is not a tty (e.g. piped input).
    """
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
                    if stop_event.is_set():
                        return ''
                    remaining = max(0.05, deadline - time.time())
                    r, _, _ = select.select([sys.stdin], [], [], min(0.25, remaining))
                    if r:
                        ch = sys.stdin.read(1)
                        if ord(ch) == 3:                   # Ctrl+C → propagate
                            raise KeyboardInterrupt
                        ch = ch.lower()
                        if ch in ('y', 'n', 'x', 's'):
                            return ch
                return ''
            finally:
                termios.tcsetattr(fd, termios.TCSADRAIN, old)
        except (ImportError, AttributeError):
            # Fallback: regular input (requires Enter)
            try:
                console.print("[dim]   (no tty raw-mode: type y/n + Enter)[/dim]")
                ans = input().strip().lower()
                if stop_event.is_set(): return ''
                return 'y' if ans in ('y', 'yes') else 'n' if ans else ''
            except:
                return ''

def _print_approval_banner(trade: dict, auto_in: int,
                           alternatives: list = None) -> None:
    """
    Print a prominent approval panel to the terminal.
    `alternatives` is a list of up to 5 dicts (from next_best + watch_pool),
    sorted by AI score, shown so the user sees what's queued up as backup.
    """
    sym    = trade.get("symbol", "?")
    price  = float(trade.get("planned_price",  trade.get("price", 0)))
    qty    = trade.get("planned_qty", 0)
    sl     = float(trade.get("stop_loss_price", trade.get("stop_loss", 0)))
    ai     = float(trade.get("ai_score", 0))
    conf   = float(trade.get("confidence_score", 0))
    rr     = float(trade.get("risk_reward_ratio", 0))
    tgts   = trade.get("targets") or {}
    t1     = float(tgts.get("t1", 0))
    t2     = float(tgts.get("t2", 0))
    t3     = float(tgts.get("t3", 0))
    entry_d = trade.get("entry") or {}
    ideal   = float(entry_d.get("ideal_entry", price))
    timing  = entry_d.get("timing", "immediate")
    analysis = trade.get("analysis") or {}
    thesis   = analysis.get("thesis", "") if isinstance(analysis, dict) else ""
    if not thesis: thesis = trade.get("thesis", "")

    ai_bar   = "█" * int(min(ai, 10)) + "░" * (10 - int(min(ai, 10)))
    conf_pct = int(conf * 100)
    conf_bar = "█" * (conf_pct // 10) + "░" * (10 - conf_pct // 10)
    cost     = price * qty

    W = 66          # inner content width
    SEP = f"╠{'═'*(W+2)}╣"

    def _row(text: str) -> str:
        text = str(text)
        if len(text) > W:
            text = text[:W-3] + "..."
        return f"║  {text.ljust(W)}  ║"

    if auto_in > 0:
        mode_line = f"⏱  AUTO-APPROVE in {auto_in}s  │  Press N now to reject"
    else:
        mode_line = f"⏳  Waiting up to 120s for your decision"

    lines = [
        "",
        f"╔{'═'*(W+2)}╗",
        _row(f"🔔  TRADE APPROVAL — {sym}"),
        SEP,
        _row(f"📌  {sym}   Entry: ₹{ideal:.2f}  ({timing})   Qty: {qty}   Cost: ₹{cost:,.0f}"),
        _row(f"🛡  SL: ₹{sl:.2f}   │   T1: ₹{t1:.0f}   T2: ₹{t2:.0f}   T3: ₹{t3:.0f}"),
        _row(f"🧠  AI: {ai:.1f}/10 {ai_bar}   Conf: {conf_pct}% {conf_bar}   R:R: {rr:.1f}x"),
    ]
    if thesis:
        lines.append(_row(f"💡  {thesis}"))

    # ── Backup alternatives section ───────────────────────────────────
    alts = [a for a in (alternatives or []) if a.get("symbol") != sym][:5]
    if alts:
        lines += [
            SEP,
            _row("📊  BACKUP QUEUE  (next best by AI score — auto-monitored)"),
            SEP,
        ]
        nums = ["①", "②", "③", "④", "⑤"]
        for n, a in enumerate(alts):
            a_sym  = a.get("symbol", "?")
            a_ai   = float(a.get("ai_score", 0))
            a_conf = int(float(a.get("confidence_score", 0)) * 100)
            a_rr   = float(a.get("risk_reward_ratio", 0))
            a_px   = float(a.get("price", 0))
            # Compact wait condition — use watch_condition or entry timing
            wc = (a.get("watch_condition") or
                  (a.get("entry") or {}).get("reasoning") or
                  (a.get("entry") or {}).get("timing") or "")
            wc_short = wc[:28] + "…" if len(wc) > 28 else wc
            tag  = "BUY" if a.get("action","").upper() == "BUY" else "WATCH"
            tag_icon = "🔥" if tag == "BUY" else "👁"
            lines.append(_row(
                f"  {nums[n]} {a_sym:<10}  AI:{a_ai:.1f}  Conf:{a_conf}%  "
                f"R:R:{a_rr:.1f}  ₹{a_px:.0f}  {tag_icon}  {wc_short}"
            ))

    lines += [
        SEP,
        _row(mode_line),
        SEP,
        _row("📱  Phone  →  tap  ✅ Approve  /  ❌ Reject  on dashboard"),
        _row("⌨   Mac    →  press  Y = Approve     N = Reject   (no Enter needed)"),
        f"╚{'═'*(W+2)}╝",
        "",
    ]
    console.print("\n".join(lines), highlight=False)

# ═══════════════════════════════════════════════════════════════════════
#  HELPERS
# ═══════════════════════════════════════════════════════════════════════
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
        if isinstance(p, str): p = p.replace("₹","").replace(",","").strip()
        return float(p)
    except: return 0.0

def write_journal_row(row: dict):
    exists = os.path.exists(TRADE_JOURNAL_CSV)
    with open(TRADE_JOURNAL_CSV, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(row.keys()))
        if not exists: w.writeheader()
        w.writerow(row)

# ═══════════════════════════════════════════════════════════════════════
#  LIVE INDICATOR ENGINE  (5-min yfinance bars — for exit signal checks)
# ═══════════════════════════════════════════════════════════════════════

# Exit reason constants — avoids stringly-typed checks across the codebase
EXIT_REASON_SL          = "stop_loss"
EXIT_REASON_TARGET      = "target"
EXIT_REASON_EOD         = "eod_liquidation"
EXIT_REASON_KILL        = "kill_switch"
EXIT_REASON_EMERGENCY   = "emergency_exit"
EXIT_REASON_SUPERTREND  = "supertrend_flip_down"
EXIT_REASON_MACD        = "macd_bearish_cross"
EXIT_REASON_VOL_EXHAUST = "volume_exhaustion"
EXIT_REASON_TRAIL       = "adaptive_trail"
EXIT_REASON_MANUAL      = "manual"
EXIT_REASON_MANUAL_MOB  = "manual_mobile"
# Reasons for which we skip the rotate prompt
ROTATE_SKIP_REASONS = {EXIT_REASON_EOD, EXIT_REASON_KILL, EXIT_REASON_EMERGENCY}

# Per-symbol live indicator cache: {sym: (result_dict, fetch_timestamp)}
_live_ind_cache: dict = {}
_live_ind_lock  = threading.Lock()

def _ema(arr, period):
    """Exponential moving average on a pre-allocated numpy array (no import needed)."""
    k   = 2.0 / (period + 1)
    out = np.zeros(len(arr))
    out[0] = arr[0]
    for i in range(1, len(arr)):
        out[i] = arr[i] * k + out[i-1] * (1 - k)
    return out

def _hma(close_arr, period=20):
    """Hull Moving Average = WMA(2×WMA(n/2) − WMA(n), sqrt(n)).
    weights.sum() computed once per call to avoid O(n²) per iteration."""
    def wma(a, n):
        weights  = np.arange(1, n+1, dtype=float)
        w_sum    = weights.sum()          # ← computed once, not per-iteration
        result   = np.full(len(a), np.nan)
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
    Fetch 5-min bars for `sym` (2-day window) and compute:
      rsi, hma_dir, vwap, macd_hist, macd_cross, supertrend_dir, cur_vol, avg_vol_10
    Results are cached per symbol for LIVE_IND_CHECK_SECS to prevent
    N simultaneous yfinance fetches when multiple positions hold the same symbol.
    Returns {} on any failure so callers can skip gracefully.
    """
    now = time.time()
    with _live_ind_lock:
        cached, ts = _live_ind_cache.get(sym, ({}, 0.0))
        if now - ts < LIVE_IND_CHECK_SECS and cached:
            return cached          # ← serve from cache

    try:
        df = yf.Ticker(f"{sym}.NS").history(period="2d", interval="5m")
        if df is None or len(df) < 20:
            return {}
        c = df["Close"].values.astype(float)
        h = df["High"].values.astype(float)
        l = df["Low"].values.astype(float)
        v = df["Volume"].values.astype(float)

        # RSI (14) — Wilder's exponential smoothing (matches researcher calc_rsi)
        deltas = np.diff(c)
        gains  = np.where(deltas > 0, deltas, 0.0)
        losses = np.where(deltas < 0, -deltas, 0.0)
        avg_g  = float(np.mean(gains[-14:])) if len(gains) >= 14 else 0.0
        avg_l  = float(np.mean(losses[-14:])) if len(losses) >= 14 else 1e-9
        rsi    = 100.0 - 100.0 / (1.0 + avg_g / max(avg_l, 1e-9))

        # HMA direction (rising/falling over last 2 valid bars)
        hma_vals = _hma(c, 20)
        valid    = hma_vals[~np.isnan(hma_vals)]
        hma_dir  = "UP" if (len(valid) >= 2 and valid[-1] > valid[-2]) else "DOWN"

        # VWAP (session, cumulative on 5-min bars)
        tp       = (h + l + c) / 3.0
        cum_v    = np.cumsum(v)
        vwap_arr = np.where(cum_v > 0, np.cumsum(tp * v) / np.where(cum_v > 0, cum_v, 1), c)
        vwap     = float(vwap_arr[-1])

        # MACD (12,26,9) — histogram + crossover direction
        macd_line  = _ema(c, 12) - _ema(c, 26)
        signal_ln  = _ema(macd_line, 9)
        macd_hist  = float(macd_line[-1] - signal_ln[-1])
        # Cross detection: was positive last bar, negative now → bearish cross
        prev_hist  = float(macd_line[-2] - signal_ln[-2]) if len(c) > 1 else macd_hist
        macd_cross = "BEARISH" if (prev_hist >= 0 and macd_hist < 0) else (
                     "BULLISH" if (prev_hist <= 0 and macd_hist > 0) else "NONE")

        # SuperTrend (10, 3.0) — proper direction-flip tracking
        atr_p = 10; mult = 3.0
        tr       = np.maximum(h - l,
                   np.maximum(np.abs(h - np.roll(c, 1)), np.abs(l - np.roll(c, 1))))
        atr_raw  = np.convolve(tr, np.ones(atr_p) / atr_p, mode='valid')
        n        = len(atr_raw)
        c_t      = c[-n:]; h_t = h[-n:]; l_t = l[-n:]
        mid      = (h_t + l_t) / 2.0
        ub       = mid + mult * atr_raw   # upper band
        lb       = mid - mult * atr_raw   # lower band
        # Walk direction with flip logic (matches researcher calc_supertrend)
        st_dir = "UP"
        for i in range(1, n):
            if st_dir == "UP":
                if c_t[i] < lb[i]:
                    st_dir = "DOWN"
            else:
                if c_t[i] > ub[i]:
                    st_dir = "UP"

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
        }
        with _live_ind_lock:
            _live_ind_cache[sym] = (result, time.time())
        return result
    except Exception:
        return {}

# ═══════════════════════════════════════════════════════════════════════
#  MAIN EXECUTOR CLASS
# ═══════════════════════════════════════════════════════════════════════
class NexusExecutor:

    def __init__(self):
        self.token        = None
        self.headers      = {}
        self.positions    = {}   # symbol -> position dict
        self.approvals    = ApprovalManager()
        self.research        = []   # BUY list from report
        self.next_best       = []   # reserves from report
        self.watch_pool      = []   # WATCH list from report (v5.1)
        self.processed       = set()  # symbols already actioned this session
        self.auto_mode       = MODE_SEMI_AUTO
        self.running         = True
        self.rescan_flag     = threading.Event()
        self.total_cap       = 50000.0  # refreshed from API
        self.session         = {"realized_pnl": 0.0, "unrealized_pnl": 0.0,
                                "wins": 0, "losses": 0, "total_trades": 0, "brokerage": 0.0}
        self.market_regime   = "RANGING"
        self.market_meta     = {}
        self.report_mtime    = 0.0
        self._lock              = threading.Lock()
        self._watch_last_check  = 0.0   # unix timestamp of last watch-pool scan
        self._last_imap         = {}    # latest instrument map for rotate prompt
        self._rotate_semaphore  = threading.Semaphore(1)  # only one rotate menu at a time

        # Telegram (optional)
        load_dotenv()
        self.tg_token   = os.getenv("TELEGRAM_BOT_TOKEN", "")
        self.tg_chat    = os.getenv("TELEGRAM_CHAT_ID", "")

    # ────────────────────────────────────────────────────────────────────
    #  AUTH
    # ────────────────────────────────────────────────────────────────────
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
            console.print("[red]❌ Token file missing. Run auth_server.py first.[/red]"); raise

    # ────────────────────────────────────────────────────────────────────
    #  CAPITAL
    # ────────────────────────────────────────────────────────────────────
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

    # ────────────────────────────────────────────────────────────────────
    #  INSTRUMENT MAPPING
    # ────────────────────────────────────────────────────────────────────
    def fetch_instrument_map(self) -> dict:
        console.print("[dim]📋 Fetching instrument map...[/dim]")
        imap = {}
        try:
            r = requests.get("https://assets.upstox.com/market-quote/instruments/exchange/NSE.csv.gz",
                             timeout=30)
            import gzip, io as _io
            with gzip.open(_io.BytesIO(r.content)) as gz:
                df = pd.read_csv(gz)
            nse = df[df['exchange'] == 'NSE_EQ']
            for _, row in nse.iterrows():
                sym = str(row.get('tradingsymbol','')).upper()
                imap[sym] = row.get('instrument_key','')
            console.print(f"[green]✅ Instrument map: {len(imap)} NSE symbols.[/green]")
        except Exception as e:
            console.print(f"[yellow]⚠️ Instrument map failed: {e}[/yellow]")
        return imap

    def get_instrument_key(self, symbol: str, imap: dict) -> str:
        sym = symbol.upper().replace(".NS","")
        key = imap.get(sym, "")
        if not key:
            console.print(f"[yellow]⚠️ No key for {sym}[/yellow]")
        return key

    # ────────────────────────────────────────────────────────────────────
    #  LIVE PRICE
    # ────────────────────────────────────────────────────────────────────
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
                    # update peak
                    if ltp > pos.get("peak_price", ltp):
                        pos["peak_price"] = ltp
                    # target progress
                    rng = pos["target"] - pos["entry_price"]
                    pos["target_progress"] = ((ltp - pos["entry_price"]) / rng * 100) if rng > 0 else 0

    # ────────────────────────────────────────────────────────────────────
    #  POSITION SIZING
    # ────────────────────────────────────────────────────────────────────
    def size_position(self, price: float, sl: float, ai_score: float = 6.0) -> int:
        """
        Dynamic position sizing by AI score (v5.3):
          AI ≥ 9.0 → 3.0% of capital at risk
          AI ≥ 8.0 → 2.5%
          AI ≥ 7.0 → 2.0%
          AI ≥ 6.0 → 1.5%
          AI < 6.0 → 1.0%
        """
        risk_pct = next((v for k, v in sorted(AI_RISK_MAP.items(), reverse=True)
                         if ai_score >= k), 0.010)
        risk_per_share = price - sl
        if risk_per_share <= 0.5: risk_per_share = price * 0.015
        avail   = self.available_capital()
        max_cap = min(avail, self.total_cap * MAX_CAPITAL_PER_STOCK)
        by_risk = int((self.total_cap * risk_pct) / risk_per_share)
        by_cap  = int(max_cap / price)
        qty     = max(MIN_QTY, min(by_risk, by_cap))
        console.print(f"[dim]   📐 Sizing: AI={ai_score:.1f} → risk={risk_pct*100:.1f}% "
                      f"→ {qty} shares @ ₹{price:.2f}[/dim]")
        return qty

    # ────────────────────────────────────────────────────────────────────
    #  RESEARCH LOADER
    # ────────────────────────────────────────────────────────────────────
    def load_research(self):
        if not os.path.exists(REPORT_FILE): return
        try:
            mt = os.path.getmtime(REPORT_FILE)
            if mt <= self.report_mtime: return  # no new report
            with open(REPORT_FILE) as f: data = json.load(f)
            self.report_mtime = mt

            # Support old list format, v5.0 dict, and new v5.1 dict
            if isinstance(data, list):
                candidates = data
                self.next_best  = []
                self.watch_pool = []
            else:
                candidates      = data.get("candidates", [])
                self.next_best  = data.get("next_best_pool", [])
                self.watch_pool = data.get("watch_list", [])   # NEW: WATCH stocks
                self.market_regime = data.get("regime", "RANGING")
                self.market_meta   = data.get("market_meta", {})

                # Log summary
                summ = data.get("summary", {})
                if summ:
                    console.print(
                        f"[cyan]📊 Report summary: "
                        f"BUY={summ.get('buy_count',0)}  "
                        f"WATCH={summ.get('watch_count',0)}  "
                        f"SKIP={summ.get('skip_count',0)}  "
                        f"(cycle {data.get('cycle','?')})[/cyan]"
                    )

            new_trades = [t for t in candidates if t.get("action") == "BUY"
                          and t.get("symbol") not in self.processed]
            if new_trades:
                console.print(f"[bold cyan]📥 New research: {len(new_trades)} BUY + "
                               f"{len(self.watch_pool)} WATCH[/bold cyan]")
                self.research = new_trades

            # Reset watch-checked flag so we re-evaluate WATCH entries
            self._watch_last_check = 0

        except Exception as e:
            console.print(f"[red]❌ Research load error: {e}[/red]")

    # ────────────────────────────────────────────────────────────────────
    #  EXECUTION PRE-SCORING  (nutana: HMA-14 + ATR volatility)
    # ────────────────────────────────────────────────────────────────────
    def calculate_execution_metrics(self, symbol: str, ai_score: float) -> dict | None:
        """
        Pre-score a candidate before deployment:
          exec_score = ai_score×50 + volatility_pct×5 ± HMA-14 trend bonus
        Returns dict with exec_score, volatility, trend, or None on failure.
        """
        try:
            hist = yf.Ticker(f"{symbol}.NS").history(period="1mo")
            if len(hist) < 20:
                return None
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
            return {"exec_score": score, "volatility": vol_pct,
                    "trend": trend, "hma": hma14}
        except Exception:
            return None

    # ────────────────────────────────────────────────────────────────────
    #  PLAN & QUEUE TRADES
    # ────────────────────────────────────────────────────────────────────
    def queue_trades(self, imap: dict):
        if not self.research: return
        if len(self.positions) >= MAX_POSITIONS:
            console.print(f"[yellow]Portfolio full ({MAX_POSITIONS} positions). Waiting for exits.[/yellow]")
            return

        slots = MAX_POSITIONS - len(self.positions)

        # Pre-score candidates with HMA-14 + ATR volatility, sort best-first
        scored = []
        for t in self.research[:slots * 2]:  # score 2× slots to find best
            ai = float(t.get("ai_score", 6.0))
            m  = self.calculate_execution_metrics(t.get("symbol",""), ai)
            if m:
                t["exec_score"] = m["exec_score"]
                t["hma_trend_live"] = m["trend"]
                console.print(f"[dim]📊 {t.get('symbol','?')}: exec_score={m['exec_score']:.0f} "
                              f"trend={m['trend']} vol={m['volatility']:.1f}%[/dim]")
            else:
                t["exec_score"] = ai * 50  # fallback
            scored.append(t)
        scored.sort(key=lambda x: x.get("exec_score", 0), reverse=True)
        to_queue = scored[:slots]
        # Remaining go back to research queue (behind any untouched items)
        self.research = scored[slots:] + self.research[slots * 2:]

        if RICH and to_queue:
            t = Table(title=f"📋 Queuing {len(to_queue)} trades for approval",
                      box=box.SIMPLE, title_style="cyan")
            t.add_column("Symbol", style="bold"); t.add_column("Entry", justify="right")
            t.add_column("SL", justify="right"); t.add_column("Target", justify="right")
            t.add_column("Qty", justify="right"); t.add_column("R:R", justify="right")
            t.add_column("Score", justify="right")

        for trade in to_queue:
            sym   = trade.get("symbol","")
            price = clean_price(trade.get("current_price") or trade.get("price", 0))
            sl    = clean_price(trade.get("stop_loss_price", 0))
            tgt   = clean_price(trade.get("intraday_target", 0))
            if price <= 0 or sl <= 0: continue

            ai_sc = float(trade.get("ai_score", 6.0))
            qty  = self.size_position(price, sl, ai_score=ai_sc)
            cost = qty * price
            if cost > self.available_capital():
                console.print(f"[yellow]⚠️ {sym}: insufficient capital (need ₹{cost:.0f})[/yellow]")
                continue

            rr   = round((tgt - price) / (price - sl), 2) if (price - sl) > 0 and tgt > price else 0.0
            conf = float(trade.get("confidence_score", 0))

            # Hard R:R floor — never trade below MIN_RR regardless of AI score
            if rr < MIN_RR:
                console.print(f"[yellow]⛔ {sym}: R:R={rr:.1f} < {MIN_RR} minimum — skipped.[/yellow]")
                continue

            trade.update({"planned_qty": qty, "planned_price": price,
                          "risk_reward_ratio": rr, "auto_approve_in": 0})

            # Auto-approval: ONLY for high-conviction trades (conf >= 0.85 AND R:R >= 1.8)
            # Low-conviction or marginal-RR trades always require manual decision
            if self.auto_mode == MODE_FULL_AUTO:
                trade["auto_approve_in"] = 5
            elif self.auto_mode == MODE_SEMI_AUTO and conf >= 0.85 and rr >= 1.8:
                trade["auto_approve_in"] = 45

            tid = self.approvals.add(trade)
            console.print(f"[cyan]📌 Queued {sym} for approval (id={tid}, conf={conf:.2f}, R:R={rr:.1f})[/cyan]")

            if RICH and to_queue:
                t.add_row(sym, f"₹{price:.2f}", f"₹{sl:.2f}", f"₹{tgt:.2f}",
                          str(qty), f"{rr:.1f}", f"{conf:.2f}")

        if RICH and to_queue:
            try: console.print(t)
            except: pass

        # Spawn approval threads for each queued trade
        for tid, tdata in list(self.approvals.pending.items()):
            if tdata.get("_thread_started"): continue
            tdata["_thread_started"] = True
            threading.Thread(target=self._approval_worker, args=(tid, tdata, imap),
                             daemon=True).start()

    def _approval_worker(self, tid: str, trade: dict, imap: dict):
        """
        Waits for approval from EITHER the Mac terminal OR the phone dashboard —
        whichever responds first wins.  Prints a prominent banner with all details.
        """
        sym     = trade.get("symbol", "")
        auto_in = trade.get("auto_approve_in", 0)

        # ── Build top-5 backup alternatives ────────────────────────────
        # Merge next_best (BUY reserves) + watch_pool (WATCH candidates),
        # sort by AI score descending, exclude the current stock, take 5.
        pool = []
        for item in list(self.next_best) + list(self.watch_pool):
            if item.get("symbol") == sym:
                continue
            if item not in pool:   # dedup by reference
                pool.append(item)
        # Dedup by symbol (keep first occurrence = highest ranked)
        seen_syms = set()
        deduped = []
        for item in pool:
            s = item.get("symbol","")
            if s and s not in seen_syms:
                seen_syms.add(s)
                deduped.append(item)
        alternatives = sorted(deduped,
                              key=lambda x: float(x.get("ai_score", 0)),
                              reverse=True)[:5]

        # ── Print hard-to-miss approval panel ──────────────────────────
        _print_approval_banner(trade, auto_in, alternatives)

        # ── Event: set once decision is made (from any source) ─────────
        decided_event = threading.Event()
        decision_src  = ["?"]   # mutable so inner threads can write it

        # ── Countdown printer (for auto-approve path) ──────────────────
        def _countdown():
            for remaining in range(auto_in - 5, 0, -5):
                for _ in range(50):                         # poll every 0.1s
                    if decided_event.is_set(): return
                    time.sleep(0.1)
                if decided_event.is_set(): return
                console.print(f"   [dim]⏱  [{sym}] Auto-approve in {remaining}s … "
                              f"press N to reject[/dim]")

        # ── Terminal single-keypress thread ─────────────────────────────
        def _term_key():
            wait_t = float(auto_in) if auto_in > 0 else 120.0
            ch = _getch_until(decided_event, wait_t)
            if decided_event.is_set():
                return          # phone already decided — nothing to do
            if ch == 'y':
                decision_src[0] = "terminal"
                self.approvals.decide(tid, "approve")
            elif ch in ('n', 'x', 's'):
                decision_src[0] = "terminal"
                self.approvals.decide(tid, "reject")
            # '' (timeout) — let the normal flow handle it

        threading.Thread(target=_term_key, daemon=True).start()
        if auto_in > 0:
            threading.Thread(target=_countdown, daemon=True).start()

        # ── Wait for first response (phone, terminal, or timeout) ───────
        wait_timeout = float(auto_in) if auto_in > 0 else 120.0
        dec = self.approvals.wait(tid, timeout=wait_timeout)

        decided_event.set()     # stop keypress + countdown threads

        if dec == "timeout":
            if auto_in > 0:
                dec = "approve"
                decision_src[0] = "auto"
            else:
                console.print(f"   [yellow]⏰ {sym}: approval timed out → SKIP[/yellow]")
                dec = "reject"
                decision_src[0] = "timeout"

        # Infer source if phone decided (beat terminal to it)
        src = decision_src[0]
        if src == "?" and dec in ("approve", "reject"):
            src = "phone"

        # ── Result banner ───────────────────────────────────────────────
        if dec == "approve":
            icon = {"terminal":"⌨️ ", "phone":"📱", "auto":"⚡"}.get(src, "✅")
            console.print(
                f"\n   {icon} [bold green]✅  {sym} APPROVED  "
                f"[{src.upper()}]  →  EXECUTING…[/bold green]\n")
            self.execute_trade(trade, imap)
        else:
            icon = {"terminal":"⌨️ ", "phone":"📱", "timeout":"⏰"}.get(src, "🧊")
            console.print(
                f"\n   {icon} [dim]🧊  {sym} REJECTED  [{src.upper()}][/dim]\n")

    # ────────────────────────────────────────────────────────────────────
    #  EXECUTE
    # ────────────────────────────────────────────────────────────────────
    def execute_trade(self, trade: dict, imap: dict):
        sym   = trade.get("symbol","")
        qty   = trade.get("planned_qty", 1)
        price = trade.get("planned_price", 0)
        sl    = clean_price(trade.get("stop_loss_price", 0))
        tgt   = clean_price(trade.get("intraday_target", 0))
        key   = self.get_instrument_key(sym, imap)

        if not key:
            console.print(f"[red]❌ {sym}: no instrument key. Skipping.[/red]"); return
        if sym in self.positions:
            console.print(f"[yellow]⚠️ {sym}: already in portfolio.[/yellow]"); return

        # Place MARKET order — product "I" = MIS (intraday), auto-squared at 3:20 PM
        payload = {"quantity": qty, "product": "I", "validity": "DAY",
                   "price": 0, "tag": "nexus_v5", "instrument_token": key,
                   "order_type": "MARKET", "transaction_type": "BUY",
                   "disclosed_quantity": 0, "trigger_price": 0, "is_amo": False}
        try:
            r = requests.post(f"{BASE_URL}/order/place", headers=self.headers,
                              json=payload, timeout=15)
            resp = r.json()
            oid  = resp.get("data", {}).get("order_id", "")
            if not oid:
                console.print(f"[red]❌ {sym}: order failed: {resp}[/red]"); return
        except Exception as e:
            console.print(f"[red]❌ {sym}: API error: {e}[/red]"); return

        # Fetch actual fill price from Upstox (market orders fill at a different price than planned)
        # Retry a few times since fill may take 1-2 seconds
        fill_price = price  # fallback to planned price
        for _attempt in range(4):
            time.sleep(1.2)
            try:
                od = requests.get(f"{BASE_URL}/order/details?order_id={oid}",
                                  headers=self.headers, timeout=10).json()
                d  = od.get("data", {})
                avg_px = float(d.get("average_price", 0))
                status = d.get("status", "")
                if avg_px > 0 and status in ("complete", "COMPLETE"):
                    fill_price = avg_px
                    break
            except: pass
        if abs(fill_price - price) > 0.01:
            console.print(f"[dim]📍 {sym}: fill @ ₹{fill_price:.2f} (planned ₹{price:.2f}, slip ₹{fill_price-price:+.2f})[/dim]")
        price = fill_price  # use actual fill for all P&L calculations

        brokerage = price * qty * BROKERAGE_PCT * 2
        atr       = float(trade.get("atr", price * 0.015))

        # Extract Gemini T1/T2/T3 targets — fall back to percentage-based if missing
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
                "peak_pnl": 0.0,     # nutana: track max profit for 70% fade protection
                "partial_exits": 0, "pyramid_done": False, "breakeven_done": False,
                "quick_lock_done": False,
                "instrument_key": key, "order_id": oid,
                "entry_time": ist_now().isoformat(),
                "sector": trade.get("sector",""),
                "confidence": float(trade.get("confidence_score", 0)),
                "ai_score":   float(trade.get("ai_score", 6.0)),   # for rotate prompt + learning
                "sub_scores": trade.get("sub_scores", {}),          # for adaptive learning
                "target_progress": 0.0,
                # Gemini-derived targets (T1/T2/T3/T4 price levels)
                "t1_price": t1_price, "t2_price": t2_price,
                "t3_price": t3_price, "t4_price": t4_price,
                # Entry timing hint from Gemini
                "entry_timing": trade.get("entry", {}).get("timing", "immediate"),
                # Catalysts and analysis for logging
                "catalysts":    trade.get("catalysts", []),
                "analysis":     trade.get("analysis", ""),
            }
            self.processed.add(sym)
            self.session["total_trades"] += 1
            self.total_cap = self.get_live_capital()

        console.print(f"[bold green]🚀 BOUGHT {qty}× {sym} @ ₹{price:.2f} | SL ₹{sl:.2f} | TGT ₹{tgt:.2f}[/bold green]")
        self.send_alert(f"🚀 <b>BOUGHT</b> {qty}× <b>{sym}</b> @ ₹{price:.2f}\n"
                        f"SL ₹{sl:.2f} | Target ₹{tgt:.2f} | R:R {trade.get('risk_reward_ratio','?')}")

    # ────────────────────────────────────────────────────────────────────
    #  EXIT
    # ────────────────────────────────────────────────────────────────────
    def place_sell(self, sym: str, qty: int, reason: str) -> bool:
        pos = self.positions.get(sym)
        if not pos: return False
        key = pos.get("instrument_key","")
        if not key: return False
        payload = {"quantity": qty, "product": "I", "validity": "DAY",
                   "price": 0, "tag": f"nexus_exit_{reason[:10]}",
                   "instrument_token": key, "order_type": "MARKET",
                   "transaction_type": "SELL",
                   "disclosed_quantity": 0, "trigger_price": 0, "is_amo": False}
        try:
            r = requests.post(f"{BASE_URL}/order/place", headers=self.headers,
                              json=payload, timeout=15)
            return bool(r.json().get("data", {}).get("order_id",""))
        except: return False

    def trigger_exit(self, sym: str, reason: str = "manual", partial_qty: int = 0):
        pos = self.positions.get(sym)
        if not pos: return
        qty = partial_qty if partial_qty > 0 else pos["qty"]
        if not self.place_sell(sym, qty, reason): return

        pnl_per_share = pos["current_price"] - pos["entry_price"]
        pnl           = pnl_per_share * qty
        brokerage     = pos["current_price"] * qty * BROKERAGE_PCT * 2

        console.print(f"[{'green' if pnl>=0 else 'red'}]📤 {'PARTIAL ' if partial_qty else ''}EXIT {qty}× {sym} @ "
                      f"₹{pos['current_price']:.2f} | P&L ₹{pnl:.2f} | Reason: {reason}[/]")

        with self._lock:
            self.session["realized_pnl"] += pnl - brokerage
            self.session["brokerage"]    += brokerage
            if partial_qty > 0 and partial_qty < pos["qty"]:
                pos["qty"] -= partial_qty
                pos["partial_exits"] += 1
                return
            # full exit
            if pnl >= 0: self.session["wins"] += 1
            else:         self.session["losses"] += 1
            del self.positions[sym]
            self.total_cap = self.get_live_capital()

        self.send_alert(f"📤 <b>{'PARTIAL ' if partial_qty else ''}EXIT</b> {qty}× <b>{sym}</b> @ "
                        f"₹{pos['current_price']:.2f}\nP&L: ₹{pnl:.2f} | {reason}")

        write_journal_row({
            "datetime": ist_now().isoformat(), "symbol": sym,
            "qty": qty, "entry": pos["entry_price"],
            "exit": pos["current_price"], "pnl": round(pnl,2),
            "brokerage": round(brokerage,2), "reason": reason,
        })
        self._save_history(sym, pos, pnl, reason)

        # ── Full-exit: offer rotate (deploy freed capital) ──────────────
        if not partial_qty and reason not in ROTATE_SKIP_REASONS:
            imap         = getattr(self, "_last_imap", {})
            # Snapshot only the fields needed — pos is already removed from self.positions
            pos_snapshot = {
                "confidence": pos.get("confidence", 0),
                "ai_score":   pos.get("ai_score", 0),
                "qty":        pos.get("qty", 1),
                "current_price": pos.get("current_price", 0),
                "entry_price":   pos.get("entry_price", 0),
            }
            threading.Thread(
                target=self._offer_rotate_prompt,
                args=(sym, pos_snapshot, pnl, imap),
                daemon=True
            ).start()

    def _save_history(self, sym, pos, pnl, reason):
        try:
            hist = []
            if os.path.exists(TRADE_HISTORY_FILE):
                with open(TRADE_HISTORY_FILE) as f: hist = json.load(f)
            hist.append({"date": ist_now().date().isoformat(), "symbol": sym,
                         "pnl": round(pnl,2), "outcome": "WIN" if pnl>=0 else "LOSS",
                         "reason": reason, "confidence": pos.get("confidence",0),
                         "sub_scores": pos.get("sub_scores",{})})
            with open(TRADE_HISTORY_FILE, "w") as f: json.dump(hist[-200:], f, indent=2)
        except: pass

    # ────────────────────────────────────────────────────────────────────
    #  ADAPTIVE TRAILING STOP — tightens as profit AND time grows
    # ────────────────────────────────────────────────────────────────────
    def _adaptive_trail_sl(self, pos: dict) -> float:
        """
        Dynamic trailing stop that auto-adjusts in two dimensions:
          • PROFIT dimension: higher the gain → tighter the trail → lock more
          • TIME dimension  : closer to EOD   → tighter the trail → exit sooner

        ATR multiplier matrix:
          profit   | normal  | 14:30+ | 15:00+
          ---------|---------|--------|-------
          +1.5%    |  1.50   |  1.00  |  0.50
          +3.0%    |  1.00   |  0.70  |  0.35
          +5.0%    |  0.60   |  0.40  |  0.20
          +8.0%    |  0.30   |  0.20  |  0.10
        """
        pct  = pos["pct_change"]
        peak = pos["peak_price"]
        atr  = pos["atr"]

        t = ist_now()
        if   t.hour >= 15:                      tf = 0.33   # after 3 PM — very tight
        elif t.hour == 14 and t.minute >= 30:   tf = 0.67   # after 2:30 — moderately tight
        else:                                   tf = 1.00   # normal hours

        if   pct >= 8.0:  base_mult = 0.30
        elif pct >= 5.0:  base_mult = 0.60
        elif pct >= 3.0:  base_mult = 1.00
        elif pct >= 1.5:  base_mult = 1.50
        else:             return pos["sl"]  # trail not active yet

        mult     = base_mult * tf
        trail_sl = peak - mult * atr

        # Ensure trail never goes below entry + cushion once breakeven is set
        # (never let a confirmed winner become a full loser)
        if pos.get("breakeven_done"):
            trail_sl = max(trail_sl, pos["entry_price"] + atr * 0.5)

        return trail_sl

    # ────────────────────────────────────────────────────────────────────
    #  POSITION MANAGEMENT (called every loop tick)
    # ────────────────────────────────────────────────────────────────────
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

            # 0. Per-stock hard ₹ stop loss (nutana PER_STOCK_STOP_LOSS)
            stock_pnl = (ltp - entry) * pos["qty"]
            if stock_pnl < -PER_STOCK_STOP_LOSS:
                console.print(f"[bold red]🚨 PER-STOCK STOP: {sym} loss ₹{stock_pnl:.0f} "
                              f"exceeds ₹{PER_STOCK_STOP_LOSS} limit — EXITING[/bold red]")
                self.trigger_exit(sym, "per_stock_stop")
                continue

            # 0b. Track peak P&L for fade protection
            if stock_pnl > pos.get("peak_pnl", 0.0):
                with self._lock:
                    if sym in self.positions:
                        pos["peak_pnl"] = stock_pnl

            # 0c. Momentum fade protection (nutana): if peak > ₹5 and now < 70% of peak → exit
            peak = pos.get("peak_pnl", 0.0)
            if peak > 5.0 and stock_pnl < peak * 0.70:
                console.print(f"[yellow]📉 MOMENTUM FADE: {sym} — peak ₹{peak:.0f} → now ₹{stock_pnl:.0f} "
                              f"(lost {(1 - stock_pnl/peak)*100:.0f}% of peak) — exiting[/yellow]")
                self.trigger_exit(sym, f"fade@{ltp:.2f}")
                continue

            # 1. Stop-loss hit
            if ltp <= sl:
                console.print(f"[red]🛑 SL HIT: {sym} @ ₹{ltp:.2f} (SL=₹{sl:.2f})[/red]")
                self.trigger_exit(sym, "stop_loss")
                continue

            # 2. Final target (T4/T3) hit — full exit remainder
            if ltp >= tgt:
                console.print(f"[green]🎯 FINAL TARGET HIT: {sym} @ ₹{ltp:.2f}[/green]")
                self.trigger_exit(sym, "target")
                continue

            # 3a. Quick profit lock — exit 20% of shares at +1.5% before trailing kicks in
            #     Guarantees we ALWAYS bank something when a stock moves our way
            if not pos.get("quick_lock_done") and pct >= QUICK_LOCK_PCT:
                ql_qty = max(1, int(pos["qty"] * 0.20))
                if ql_qty < pos["qty"]:
                    pct_gain = (ltp / entry - 1) * 100
                    console.print(f"[cyan]💰 QUICK LOCK: {sym} @ ₹{ltp:.2f} (+{pct_gain:.1f}%) — "
                                  f"locking 20% ({ql_qty} shares)[/cyan]")
                    self.trigger_exit(sym, f"quick_lock@{ltp:.2f}", partial_qty=ql_qty)
                    with self._lock:
                        if sym in self.positions: pos["quick_lock_done"] = True

            # 3b. Breakeven SL — only after +4% AND at least T1 already hit
            #     Cushion = 0.5×ATR so normal noise doesn't trigger it immediately
            if (not pos.get("breakeven_done")
                    and pct >= BREAKEVEN_TRIGGER
                    and pos.get("partial_exits", 0) >= 1):
                new_sl = entry + (atr * 0.5)   # 50% ATR breathing room above entry
                if new_sl > sl:
                    with self._lock: pos["sl"] = new_sl; pos["breakeven_done"] = True
                    console.print(f"[dim]🔒 {sym}: Breakeven SL → ₹{new_sl:.2f} (0.5×ATR cushion)[/dim]")

            # 4. Adaptive trailing stop (profit × time matrix)
            if pct >= TRAILING_ACTIVATE:
                new_trail = self._adaptive_trail_sl(pos)
                if new_trail > pos["sl"]:
                    with self._lock:
                        old = pos["sl"]
                        pos["sl"] = new_trail
                    if abs(new_trail - old) > 0.02:
                        t = ist_now()
                        console.print(f"[dim]📐 {sym} trail SL: ₹{old:.2f} → ₹{new_trail:.2f} "
                                      f"(+{pct:.1f}%, {t.hour:02d}:{t.minute:02d})[/dim]")
                if ltp <= pos["sl"]:
                    self.trigger_exit(sym, "adaptive_trail"); continue

            # 5. Partial exits — use Gemini T1/T2/T3 price levels (fall back to %)
            t1 = pos.get("t1_price", entry * (1 + PARTIAL1_PCT / 100))
            t2 = pos.get("t2_price", entry * (1 + PARTIAL2_PCT / 100))
            t3 = pos.get("t3_price", entry * (1 + PARTIAL3_PCT / 100))

            if pos["partial_exits"] == 0 and ltp >= t1:
                p_qty = max(1, int(pos["qty"] * 0.25))
                pct_gain = (ltp / entry - 1) * 100
                console.print(f"[cyan]✂️ T1 hit: {sym} @ ₹{ltp:.2f} (+{pct_gain:.1f}%) — "
                               f"exiting 25% ({p_qty} shares)[/cyan]")
                self.trigger_exit(sym, f"partial_T1@{ltp:.2f}", partial_qty=p_qty)

            elif pos["partial_exits"] == 1 and ltp >= t2:
                p_qty = max(1, int(pos["qty"] * 0.33))
                pct_gain = (ltp / entry - 1) * 100
                console.print(f"[cyan]✂️ T2 hit: {sym} @ ₹{ltp:.2f} (+{pct_gain:.1f}%) — "
                               f"exiting 33% ({p_qty} shares)[/cyan]")
                self.trigger_exit(sym, f"partial_T2@{ltp:.2f}", partial_qty=p_qty)

            elif pos["partial_exits"] == 2 and ltp >= t3:
                p_qty = max(1, int(pos["qty"] * 0.50))
                pct_gain = (ltp / entry - 1) * 100
                console.print(f"[cyan]✂️ T3 hit: {sym} @ ₹{ltp:.2f} (+{pct_gain:.1f}%) — "
                               f"exiting 50% ({p_qty} shares), trailing rest[/cyan]")
                self.trigger_exit(sym, f"partial_T3@{ltp:.2f}", partial_qty=p_qty)

            # 6. Multi-strategy live signal checks (SuperTrend, HMA, VWAP, RSI, MACD, Vol)
            self._check_live_signals(sym, pos)

            # 7. Pyramid trigger — offer add-more to mobile
            if not pos["pyramid_done"] and pct >= PYRAMID_TRIGGER_PCT:
                with self._lock: pos["pyramid_ready"] = True

    # ────────────────────────────────────────────────────────────────────
    #  MANUAL TRADE DETECTION  (nutana pattern — every 3rd tick)
    # ────────────────────────────────────────────────────────────────────
    def _detect_manual_trades(self, imap: dict):
        """
        Compare Upstox API positions with local self.positions each cycle:
          • Manual exit  → remove from local tracking, suggest next best from research
          • Manual entry → sync into local tracking with default SL/target
        """
        try:
            pr = requests.get(f"{BASE_URL}/portfolio/short-term-positions",
                              headers=self.headers, timeout=8).json()
            api_pos = {p["trading_symbol"]: p
                       for p in pr.get("data", [])
                       if int(p.get("quantity", 0)) > 0}
        except Exception:
            return  # non-critical — skip this tick

        local_syms = set(self.positions.keys())
        api_syms   = set(api_pos.keys())

        # A. Detect manual exits (was in local, now gone from Upstox)
        for sym in local_syms - api_syms:
            console.print(f"[yellow]👋 Manual exit detected: {sym}. Removing from tracking.[/yellow]")
            with self._lock:
                pos = self.positions.pop(sym, None)
            if pos:
                pnl = (pos.get("current_price", pos["entry_price"]) - pos["entry_price"]) * pos.get("qty", 1)
                self.session["realized_pnl"] = self.session.get("realized_pnl", 0) + pnl
            # Offer next best from pending research pool
            if self.research:
                nb = self.research[0]
                console.print(
                    f"[cyan]💡 Slot opened — next best: [bold]{nb.get('symbol','?')}[/bold] "
                    f"AI={nb.get('ai_score',0):.1f} conf={nb.get('confidence_score',0)*100:.0f}%[/cyan]"
                )

        # B. Detect manual entries (present in Upstox but not tracked locally)
        for sym in api_syms - local_syms:
            p = api_pos[sym]
            avg  = float(p.get("average_price", 0))
            qty  = int(p.get("quantity", 0))
            if avg <= 0 or qty <= 0:
                continue
            key  = p.get("instrument_token", "")
            tgt  = avg * 1.02   # default +2% target
            sl   = avg * 0.98   # default -2% SL
            console.print(f"[yellow]⚠️ Manual entry detected: {sym} @ ₹{avg:.2f} — syncing "
                          f"with default SL ₹{sl:.2f} / target ₹{tgt:.2f}[/yellow]")
            with self._lock:
                self.positions[sym] = {
                    "symbol": sym, "qty": qty, "entry_price": avg,
                    "current_price": avg, "sl": sl, "target": tgt,
                    "original_sl": sl, "atr": avg * 0.015,
                    "peak_price": avg, "unrealized_pnl": 0.0, "pct_change": 0.0,
                    "peak_pnl": 0.0,
                    "partial_exits": 0, "pyramid_done": False, "breakeven_done": False,
                    "quick_lock_done": False,
                    "instrument_key": key,
                    "entry_time": ist_now().isoformat(),
                    "t1_price": avg * 1.02, "t2_price": avg * 1.04,
                    "t3_price": avg * 1.06, "t4_price": avg * 1.08,
                    "confidence": 0.5, "ai_score": 6.0,
                    "sub_scores": {}, "target_progress": 0.0,
                    "catalysts": [], "analysis": "Manual entry — default params applied",
                }

    # ────────────────────────────────────────────────────────────────────
    #  VOLUME EXHAUSTION DETECTION
    # ────────────────────────────────────────────────────────────────────
    # ────────────────────────────────────────────────────────────────────
    #  MULTI-STRATEGY LIVE INDICATOR CHECKS  (v5.3)
    # ────────────────────────────────────────────────────────────────────
    def _check_live_signals(self, sym: str, pos: dict):
        """
        Called from manage_positions every LIVE_IND_CHECK_SECS.
        Uses 5-min yfinance bars to detect:
          1. SuperTrend flip DOWN  → immediate full exit
          2. MACD bearish cross    → exit 50% after T1
          3. RSI overbought (>78)  → exit 33% after T1
          4. VWAP break            → exit 50% after T1
          5. HMA break             → tighten SL aggressively after T1
          6. Volume exhaustion     → tighten SL + offer rotate
        """
        now = time.time()
        # ── TOCTOU-safe timestamp guard (check+set under same lock) ───
        with self._lock:
            if now - pos.get("_live_sig_ts", 0) < LIVE_IND_CHECK_SECS:
                return
            pos["_live_sig_ts"] = now   # claim the slot before releasing lock

        ind = compute_live_indicators(sym)   # may use cache — non-blocking
        if not ind:
            return

        ltp     = pos["current_price"]
        entry   = pos["entry_price"]
        partial = pos.get("partial_exits", 0)
        pct     = pos.get("pct_change", 0)

        # ── 1. SuperTrend flip DOWN → full exit ────────────────────────
        if SUPERTREND_FLIP_EXIT and ind.get("supertrend_dir") == "DOWN":
            console.print(f"[bold red]🔻 {sym}: SuperTrend FLIPPED DOWN @ "
                          f"₹{ltp:.2f} (+{pct:.1f}%) — EXITING FULL[/bold red]")
            self.send_alert(f"🔻 <b>{sym}</b> SuperTrend flip DOWN — exiting full")
            self.trigger_exit(sym, EXIT_REASON_SUPERTREND)
            return

        # ── 2. MACD confirmed bearish cross (not just negative hist) ───
        if MACD_CROSS_EXIT and partial >= 1 and ind.get("macd_cross") == "BEARISH":
            if not pos.get("_macd_exit_done"):
                p_qty = max(1, int(pos["qty"] * 0.50))
                console.print(f"[yellow]📉 {sym}: MACD bearish cross — "
                              f"taking 50% off ({p_qty} shares)[/yellow]")
                self.trigger_exit(sym, EXIT_REASON_MACD, partial_qty=p_qty)
                with self._lock: pos["_macd_exit_done"] = True
                return

        # ── 3. RSI overbought exit after T1 ───────────────────────────
        rsi = ind.get("rsi", 50)
        if partial >= 1 and rsi > RSI_OVERBOUGHT_EXIT:
            if not pos.get("_rsi_exit_done"):
                p_qty = max(1, int(pos["qty"] * 0.33))
                console.print(f"[yellow]⚡ {sym}: RSI={rsi:.0f} overbought — "
                              f"trimming 33% ({p_qty} shares)[/yellow]")
                self.trigger_exit(sym, f"rsi_overbought_{rsi:.0f}", partial_qty=p_qty)
                with self._lock: pos["_rsi_exit_done"] = True
                return

        # ── 4. VWAP break after T1 → exit 50% ─────────────────────────
        vwap = ind.get("vwap", 0)
        if vwap > 0 and partial >= 1 and ltp < vwap * (1 - VWAP_BREAK_THRESHOLD):
            if not pos.get("_vwap_exit_done"):
                p_qty = max(1, int(pos["qty"] * 0.50))
                console.print(f"[yellow]📊 {sym}: VWAP break (₹{vwap:.2f}) — "
                              f"exiting 50% ({p_qty} shares)[/yellow]")
                self.trigger_exit(sym, f"vwap_break", partial_qty=p_qty)
                with self._lock: pos["_vwap_exit_done"] = True
                return

        # ── 5. HMA direction flip after T1 → tighten SL ───────────────
        if HMA_BREAK_TIGHTEN and partial >= 1 and ind.get("hma_dir") == "DOWN":
            if not pos.get("_hma_tightened"):
                tight_sl = pos["peak_price"] - 0.40 * pos["atr"]
                tight_sl = max(tight_sl, entry + 0.05)
                with self._lock:
                    if tight_sl > pos["sl"]:
                        pos["sl"] = tight_sl
                        pos["_hma_tightened"] = True
                console.print(f"[dim]📐 {sym}: HMA DOWN — SL tightened → ₹{tight_sl:.2f}[/dim]")

        # ── 6. Volume exhaustion → tighten SL + offer rotate ──────────
        if pct >= 0.5:
            cur_vol = ind.get("cur_vol", 0)
            avg_vol = ind.get("avg_vol_10", 1)
            if avg_vol > 0 and cur_vol / avg_vol < 0.30 and partial >= 1:
                console.print(
                    f"[yellow]📉 {sym}: Volume exhaustion "
                    f"(cur={cur_vol:.0f}, avg={avg_vol:.0f}, "
                    f"ratio={cur_vol/avg_vol:.2f}). Tightening SL.[/yellow]"
                )
                tight_sl = pos["peak_price"] - 0.30 * pos["atr"]
                tight_sl = max(tight_sl, entry + 0.05)
                with self._lock:
                    if tight_sl > pos["sl"]:
                        pos["sl"] = tight_sl
                self.send_alert(
                    f"📉 <b>{sym}</b> volume exhaustion — SL tightened to ₹{tight_sl:.2f}"
                )
                # Auto-rotate: offer next WATCH stock immediately
                if ROTATE_ON_EXHAUST:
                    pos_snap = {
                        "confidence":    pos.get("confidence", 0),
                        "ai_score":      pos.get("ai_score", 0),
                        "qty":           pos.get("qty", 1),
                        "current_price": pos.get("current_price", 0),
                        "entry_price":   pos.get("entry_price", 0),
                    }
                    threading.Thread(
                        target=self._offer_rotate_prompt,
                        args=(sym, pos_snap, None, self._last_imap, True),
                        daemon=True
                    ).start()

    def _check_volume_exhaustion(self, sym: str, pos: dict):
        """Legacy wrapper — now handled inside _check_live_signals."""
        pass   # kept for back-compat, logic moved to _check_live_signals

    # ────────────────────────────────────────────────────────────────────
    #  ROTATE PROMPT — offer buy-more or next stock after exit / exhaust
    # ────────────────────────────────────────────────────────────────────
    def _offer_rotate_prompt(self, freed_sym: str, pos: dict, pnl,
                              imap: dict, volume_exhaust: bool = False):
        """
        After a full exit (or volume exhaustion), show a quick interactive menu:

          FREE SLOT: HEXT exited (+₹840).  What next?
          [A] Add more HEXT     AI:6.6  Conf:75%  R:R:3.4
          [1] IGIL              AI:7.3  Conf:75%  R:R:2.6  → wait S1 ₹300
          [2] CERA              AI:7.2  Conf:70%  R:R:1.8  → pullback ₹4800
          [3] ANGELONE          AI:7.0  Conf:78%  R:R:2.0  → dip ₹225
          [S] Skip / do nothing
          Press key (A/1/2/3/S) — auto-skip in 30s

        Terminal: single keypress. Phone: mobile dashboard buttons.
        """
        if not self._rotate_semaphore.acquire(blocking=False):
            return  # another rotate menu is already showing; discard this one

        try:
            self._offer_rotate_prompt_inner(freed_sym, pos, pnl, imap, volume_exhaust)
        finally:
            self._rotate_semaphore.release()

    def _offer_rotate_prompt_inner(self, freed_sym: str, pos: dict, pnl,
                                   imap: dict, volume_exhaust: bool = False):
        """Inner implementation; called only when the semaphore is held."""
        # None-safe P&L string
        if pnl is None:
            pnl_str = ""
        elif pnl >= 0:
            pnl_str = f"+₹{pnl:.0f}"
        else:
            pnl_str = f"-₹{abs(pnl):.0f}"
        action  = "Volume dying, SL tightened" if volume_exhaust else f"Exited {freed_sym} {pnl_str}"

        # Build alternatives: sort by AI score, exclude already held or seen symbols
        # O(N) dedup via set instead of O(N²) list scan
        held         = set(self.positions.keys())
        seen_symbols = set(held)
        pool         = []
        for item in list(self.next_best) + list(self.watch_pool):
            s = item.get("symbol", "")
            if s and s not in seen_symbols:
                seen_symbols.add(s)
                pool.append(item)
        pool.sort(key=lambda x: float(x.get("ai_score", 0)), reverse=True)
        alts = pool[:3]   # top 3

        W   = 66
        SEP = f"╠{'═'*(W+2)}╣"
        def _r(t):
            t = str(t)
            return f"║  {t[:W].ljust(W)}  ║"

        lines = [
            "",
            f"╔{'═'*(W+2)}╗",
            _r(f"💰  FREE SLOT — {action}"),
            SEP,
        ]

        # Option A: same stock (if still bullish & not volume-exhaust)
        a_ai   = float(pos.get("confidence", 0)) * 10
        a_conf = int(float(pos.get("confidence", 0)) * 100)
        if not volume_exhaust:
            lines.append(_r(f"  [A]  Add MORE {freed_sym:<10}  "
                            f"AI:{a_ai:.1f}  Conf:{a_conf}%  (re-entry at market)"))
        # Options 1-3: next best stocks
        nums = ["1", "2", "3"]
        for n, a in enumerate(alts):
            a_sym  = a.get("symbol", "?")
            a_ai   = float(a.get("ai_score", 0))
            a_conf = int(float(a.get("confidence_score", 0)) * 100)
            a_rr   = float(a.get("risk_reward_ratio", 0))
            a_px   = float(a.get("price", 0))
            wc     = (a.get("watch_condition") or
                      (a.get("entry") or {}).get("reasoning") or "")
            wc_s   = wc[:25] + "…" if len(wc) > 25 else wc
            sigs   = a.get("signals_aligned", "?")
            lines.append(_r(
                f"  [{nums[n]}]  {a_sym:<10}  AI:{a_ai:.1f}  Conf:{a_conf}%  "
                f"R:R:{a_rr:.1f}  ₹{a_px:.0f}  Sigs:{sigs}/8  {wc_s}"
            ))

        lines += [
            _r("  [S]  Skip / do nothing"),
            SEP,
            _r(f"⌨  Press A/1/2/3/S on Mac  │  tap on phone  (auto-skip {ROTATE_PROMPT_SECS}s)"),
            f"╚{'═'*(W+2)}╝",
            "",
        ]
        console.print("\n".join(lines), highlight=False)

        # ── Wait for keypress ──────────────────────────────────────────
        stop_ev = threading.Event()
        ch = _getch_until(stop_ev, float(ROTATE_PROMPT_SECS))

        if ch == 'a' and not volume_exhaust:
            # Re-enter same stock at market
            if freed_sym not in self.positions and len(self.positions) < MAX_POSITIONS:
                re_trade = dict(pos)
                re_trade.update({
                    "symbol": freed_sym,
                    "planned_qty": pos.get("qty", 1),
                    "planned_price": pos.get("current_price", pos.get("entry_price", 0)),
                    "auto_approve_in": 5,
                    "action": "BUY",
                    "confidence_score": pos.get("confidence", 0),
                    "ai_score": pos.get("ai_score", 0),
                })
                tid = self.approvals.add(re_trade)
                threading.Thread(
                    target=self._approval_worker, args=(tid, re_trade, imap),
                    daemon=True
                ).start()
                console.print(f"[green]⚡ Re-entering {freed_sym} …[/green]")
        elif ch in ('1','2','3'):
            idx = int(ch) - 1
            if idx < len(alts):
                chosen = alts[idx]
                c_sym  = chosen.get("symbol","")
                if c_sym not in self.positions and len(self.positions) < MAX_POSITIONS:
                    c_price = float(chosen.get("price", 0))
                    c_sl    = float((chosen.get("entry") or {}).get("stop_loss",
                              c_price * 0.97))
                    c_tgt   = float((chosen.get("targets") or {}).get("t3", c_price * 1.04))
                    ai_sc   = float(chosen.get("ai_score", 6))
                    qty     = self.size_position(c_price, c_sl, ai_sc)
                    trade = dict(chosen)
                    trade.update({
                        "planned_qty": qty, "planned_price": c_price,
                        "stop_loss_price": c_sl, "intraday_target": c_tgt,
                        "auto_approve_in": 5,
                    })
                    tid = self.approvals.add(trade)
                    threading.Thread(
                        target=self._approval_worker, args=(tid, trade, imap),
                        daemon=True
                    ).start()
                    console.print(f"[green]⚡ Queuing {c_sym} for entry…[/green]")
        else:
            console.print(f"[dim]   Skipped rotate prompt.[/dim]")

    # ────────────────────────────────────────────────────────────────────
    #  WATCH POOL MONITORING — auto-promote WATCH → BUY if entry triggered
    # ────────────────────────────────────────────────────────────────────
    def monitor_watch_pool(self, imap: dict):
        """
        Called every main loop tick. For each WATCH stock, checks whether the
        entry condition is now satisfied (price near ideal_entry or breakout
        above R1) and promotes it to the approval queue if so.
        Runs a lightweight LTP check every 2 minutes to avoid rate limits.
        """
        if not self.watch_pool: return
        if len(self.positions) >= MAX_POSITIONS: return  # portfolio full

        now = time.time()
        if now - self._watch_last_check < 120: return  # check every 2 min
        self._watch_last_check = now

        console.print(f"[dim]👁  Checking {len(self.watch_pool)} WATCH stocks for entry triggers...[/dim]")

        triggered = []
        for w in self.watch_pool:
            sym = w.get("symbol", "")
            if sym in self.positions or sym in self.processed:
                continue

            # Fetch live price
            key = self.get_instrument_key(sym, imap)
            ltp = self.get_live_price(key) if key else 0.0
            if ltp <= 0:
                # fallback: quick yfinance poll (yf already imported at module level)
                try:
                    tk  = yf.Ticker(f"{sym}.NS")
                    ltp = float(tk.fast_info.get("last_price", 0) or
                                tk.history(period="1d", interval="1m")['Close'].iloc[-1])
                except: continue

            entry_d      = w.get("entry", {})
            timing       = entry_d.get("timing", "immediate")
            ideal_entry  = clean_price(entry_d.get("ideal_entry", ltp))
            watch_cond   = w.get("watch_condition", "")
            r1           = clean_price(w.get("r1", ltp * 1.01))

            entry_hit = False
            reason    = ""

            if timing == "on_dip":
                # Entry when price pulls back to ideal_entry ± 0.3%
                if ltp <= ideal_entry * 1.003:
                    entry_hit = True
                    reason    = f"Dip to ₹{ltp:.2f} (ideal: ₹{ideal_entry:.2f})"

            elif timing == "on_breakout":
                # Entry when price breaks above R1
                if ltp >= r1:
                    entry_hit = True
                    reason    = f"Breakout above ₹{r1:.2f} → ₹{ltp:.2f}"

            elif timing == "immediate":
                # Was WATCH due to non-timing reason — recheck if it's still a good setup
                # Simple heuristic: price within 1% of ideal_entry and still above VWAP proxy
                if ltp <= ideal_entry * 1.01:
                    entry_hit = True
                    reason    = f"Price ₹{ltp:.2f} in entry zone (ideal: ₹{ideal_entry:.2f})"

            if entry_hit:
                # Patch the trade dict with current live price
                w_copy = dict(w)
                w_copy["current_price"] = ltp
                w_copy["planned_price"] = ltp
                sl   = clean_price(w_copy.get("stop_loss_price", ltp * 0.985))
                tgt  = clean_price(w_copy.get("intraday_target",  ltp * 1.03))
                # Hard R:R check before triggering WATCH entry
                rr_now = round((tgt - ltp) / (ltp - sl), 2) if (ltp - sl) > 0 and tgt > ltp else 0.0
                if rr_now < MIN_RR:
                    console.print(f"[dim]⛔ WATCH {sym}: R:R={rr_now:.1f} at current price — skipped (min {MIN_RR})[/dim]")
                    continue
                qty  = self.size_position(ltp, sl)
                conf = float(w_copy.get("confidence_score", 0))
                auto_in = 45 if (self.auto_mode != MODE_MANUAL and conf >= 0.75 and rr_now >= 1.8) else 0
                w_copy.update({
                    "planned_qty": qty, "action": "BUY",
                    "stop_loss_price": sl, "intraday_target": tgt,
                    "risk_reward_ratio": rr_now,
                    "auto_approve_in": auto_in,
                })
                console.print(
                    f"[bold yellow]👁→🔥 WATCH triggered: {sym} — {reason}[/bold yellow]"
                )
                self.send_alert(
                    f"👁→🔥 <b>WATCH triggered</b>: <b>{sym}</b> @ ₹{ltp:.2f}\n{reason}"
                )
                tid = self.approvals.add(w_copy)
                threading.Thread(target=self._approval_worker, args=(tid, w_copy, imap),
                                 daemon=True).start()
                triggered.append(sym)

        # Remove triggered stocks from watch pool
        if triggered:
            self.watch_pool = [w for w in self.watch_pool if w.get("symbol") not in triggered]

    # ────────────────────────────────────────────────────────────────────
    #  ADD POSITION (from mobile "More" button)
    # ────────────────────────────────────────────────────────────────────
    def handle_add_position(self, symbol: str, add_type: str, imap: dict):
        if add_type == "same":
            pos = self.positions.get(symbol)
            if not pos:
                console.print(f"[yellow]⚠️ {symbol}: not in portfolio for pyramid.[/yellow]"); return
            if pos.get("pyramid_done"):
                console.print(f"[yellow]{symbol}: already pyramided.[/yellow]"); return
            add_qty = max(1, int(pos["qty"] * 0.30))
            avail   = self.available_capital()
            if add_qty * pos["current_price"] > avail:
                console.print(f"[yellow]{symbol}: insufficient capital for pyramid.[/yellow]"); return
            # Synthesize a trade dict for _approval_worker
            synth = {**pos, "planned_qty": add_qty,
                     "planned_price": pos["current_price"],
                     "confidence_score": pos["confidence"],
                     "auto_approve_in": 0}
            self.execute_trade(synth, imap)
            with self._lock: pos["pyramid_done"] = True
            console.print(f"[green]🔺 Pyramided {add_qty}× {symbol}[/green]")

        elif add_type == "new":
            if not self.next_best:
                console.print("[yellow]No next_best pool available.[/yellow]"); return
            nb = self.next_best.pop(0)
            nb_sym = nb.get("symbol","")
            if nb_sym in self.positions or nb_sym in self.processed:
                console.print(f"[yellow]{nb_sym} already active. Skipping.[/yellow]"); return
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
            console.print(f"[cyan]📌 Next-best {nb_sym} queued for approval.[/cyan]")

    # ────────────────────────────────────────────────────────────────────
    #  KILL SWITCH & EOD
    # ────────────────────────────────────────────────────────────────────
    def check_kill_switch(self):
        session_pnl = self.session["realized_pnl"] + sum(
            p.get("unrealized_pnl",0) for p in self.positions.values())
        if self.total_cap > 0 and session_pnl / self.total_cap < KILL_SWITCH_PCT:
            console.print(f"[bold red]🚨 KILL SWITCH: session P&L {session_pnl:.0f} ({session_pnl/self.total_cap*100:.1f}%)[/bold red]")
            self.send_alert(f"🚨 <b>KILL SWITCH TRIGGERED</b>\nSession P&L: ₹{session_pnl:.2f}")
            self.emergency_exit()

    def emergency_exit(self):
        console.print("[bold red]🚨 EMERGENCY EXIT — closing all positions[/bold red]")
        for sym in list(self.positions.keys()):
            self.trigger_exit(sym, "emergency_exit")

    def check_eod(self):
        t = ist_now()
        if t.hour == EOD_EXIT_HOUR and t.minute >= EOD_EXIT_MINUTE:
            if self.positions:
                console.print(
                    f"[bold yellow]⏰ 3:10 PM SHARP — EOD LIQUIDATION "
                    f"({len(self.positions)} positions)[/bold yellow]"
                )
                for sym in list(self.positions.keys()):
                    pos = self.positions.get(sym, {})
                    pnl = (pos.get("current_price",0) - pos.get("entry_price",0)) * pos.get("qty",0)
                    col = "green" if pnl >= 0 else "red"
                    console.print(
                        f"[{col}]  ⏰ EOD exit {sym} @ ₹{pos.get('current_price',0):.2f} "
                        f"P&L:[{col}]₹{pnl:+.0f}[/{col}][/{col}]"
                    )
                    self.trigger_exit(sym, "eod_liquidation")

    # ────────────────────────────────────────────────────────────────────
    #  STATE SNAPSHOT (for mobile + GUI)
    # ────────────────────────────────────────────────────────────────────
    def get_state(self) -> dict:
        unrealized = sum(p.get("unrealized_pnl",0) for p in self.positions.values())
        with self._lock:
            pos_list = [
                {k: v for k, v in p.items()
                 if k not in ("instrument_key","order_id","_thread_started")}
                for p in self.positions.values()
            ]
            pending_list = self.approvals.snapshot()

        return {
            "pending_trades":   pending_list,
            "positions":        pos_list,
            "session":          {**self.session, "unrealized_pnl": round(unrealized,2)},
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
            with open(STATE_FILE, "w") as f:
                json.dump(self.get_state(), f, indent=2)
        except: pass

    # ────────────────────────────────────────────────────────────────────
    #  TELEGRAM
    # ────────────────────────────────────────────────────────────────────
    def send_alert(self, msg: str):
        send_telegram(msg, self.tg_token, self.tg_chat)

    # ────────────────────────────────────────────────────────────────────
    #  MOBILE SERVER
    # ────────────────────────────────────────────────────────────────────
    def start_mobile_server(self, imap: dict):
        if not FLASK_OK:
            console.print("[yellow]Mobile server disabled (Flask not installed).[/yellow]")
            return

        app = Flask(__name__)
        app.config["SECRET_KEY"] = "nexus_v5"
        exec_ref = self

        @app.route("/")
        def dashboard():
            return render_template_string(MOBILE_HTML)

        @app.route("/api/state")
        def api_state():
            return jsonify(exec_ref.get_state())

        @app.route("/api/decide/<tid>", methods=["POST"])
        def api_decide(tid):
            dec = request.json.get("decision","reject")
            exec_ref.approvals.decide(tid, dec)
            return jsonify({"ok": True})

        @app.route("/api/exit/<symbol>", methods=["POST"])
        def api_exit(symbol):
            exec_ref.trigger_exit(symbol, "manual_mobile")
            return jsonify({"ok": True})

        @app.route("/api/emergency_exit", methods=["POST"])
        def api_emergency():
            exec_ref.emergency_exit()
            return jsonify({"ok": True})

        @app.route("/api/add_position", methods=["POST"])
        def api_add():
            d   = request.json
            sym = d.get("symbol","")
            typ = d.get("type","new")
            threading.Thread(target=exec_ref.handle_add_position,
                             args=(sym, typ, imap), daemon=True).start()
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
            log = logging.getLogger("werkzeug"); log.setLevel(logging.ERROR)
            app.run(host="0.0.0.0", port=MOBILE_PORT, debug=False, use_reloader=False)

        t = threading.Thread(target=_run, daemon=True); t.start()

        # Print access info
        ip  = get_local_ip()
        url = f"http://{ip}:{MOBILE_PORT}"
        console.print(f"\n[bold cyan]📱 MOBILE DASHBOARD → {url}[/bold cyan]")
        console.print(f"[dim]   Open in phone browser (same WiFi) to approve/reject trades live[/dim]")

        # QR code (optional)
        try:
            import qrcode as qr_mod
            qr = qr_mod.QRCode(border=1)
            qr.add_data(url); qr.make(fit=True)
            console.print("[dim]QR Code (scan with phone):[/dim]")
            qr.print_ascii(invert=True)
        except:
            console.print(f"[dim]   (Install 'qrcode' for QR: pip install qrcode)[/dim]")

    # ────────────────────────────────────────────────────────────────────
    #  MAIN AGENTIC LOOP
    # ────────────────────────────────────────────────────────────────────
    def run(self):
        self.load_token()
        imap = self.fetch_instrument_map()
        self._last_imap = imap   # stored for rotate prompt access
        self.total_cap = self.get_live_capital()

        # ── Capital confirmation / override ─────────────────────────────
        mode_label = ('MANUAL' if self.auto_mode == MODE_MANUAL
                      else 'SEMI-AUTO' if self.auto_mode == MODE_SEMI_AUTO
                      else 'FULL-AUTO')
        console.print(
            f"\n[bold green]💰 Capital fetched from Upstox: ₹{self.total_cap:,.2f}[/bold green]  "
            f"[dim](Max positions: {MAX_POSITIONS} | Mode: {mode_label})[/dim]")
        try:
            override = input(
                f"   Press Enter to use ₹{self.total_cap:,.0f}  "
                f"or type a different amount: ").strip()
            if override:
                val = float(override.replace("₹","").replace(",",""))
                if val > 0:
                    self.total_cap = val
                    console.print(f"   [cyan]✏️  Capital set to ₹{self.total_cap:,.2f}[/cyan]")
        except (EOFError, ValueError):
            pass   # non-interactive / bad input → keep API value

        console.print(f"\n[bold green]💰 Trading capital: ₹{self.total_cap:,.2f} | "
                      f"Max positions: {MAX_POSITIONS} | Mode: {mode_label}[/bold green]")

        # ── Upstox open-position audit on startup ────────────────────────
        # Warn about any positions from previous sessions the executor doesn't know about
        try:
            pr = requests.get(f"{BASE_URL}/portfolio/short-term-positions",
                              headers=self.headers, timeout=10).json()
            live_pos = [p for p in pr.get("data", []) if int(p.get("quantity", 0)) != 0]
            if live_pos:
                console.print("\n[bold yellow]⚠️  UPSTOX OPEN POSITIONS DETECTED (from prior session):[/bold yellow]")
                for p in live_pos:
                    qty  = int(p.get("quantity", 0))
                    sym  = p.get("trading_symbol", "?")
                    avg  = float(p.get("average_price", 0))
                    ltp  = float(p.get("last_price", avg))
                    pnl  = (ltp - avg) * qty
                    direction = "LONG" if qty > 0 else f"SHORT ({qty})"
                    color = "green" if pnl >= 0 else "red"
                    console.print(f"   [{color}]{sym}: {direction} | Avg ₹{avg:.2f} | LTP ₹{ltp:.2f} | P&L ₹{pnl:.2f}[/{color}]")
                console.print("[yellow]   → These are NOT tracked by executor. Exit them manually on Upstox if needed.[/yellow]\n")
        except Exception as _e:
            pass  # non-critical — executor can still run

        self.start_mobile_server(imap)

        if RICH:
            console.print(Panel.fit(
                "[bold green]NEXUS ALPHA EXECUTOR v5.3 RUNNING[/bold green]\n"
                "[dim]T1/T2/T3 Gemini targets | WATCH monitoring | Volume exhaustion[/dim]\n"
                "[dim]Monitoring positions every 10s | Mobile dashboard active[/dim]\n"
                "[dim]Ctrl+C for graceful shutdown[/dim]",
                border_style="green"))

        tick = 0
        try:
            while self.running:
                tick += 1

                # Every tick: refresh prices + manage exits
                if self.positions:
                    self.refresh_all_prices(imap)
                    self.manage_positions()
                    self.check_kill_switch()

                    # ── Compact live P&L line every tick ───────────────
                    unreal  = sum(p.get("unrealized_pnl", 0) for p in self.positions.values())
                    real    = self.session.get("realized_pnl", 0.0)
                    total   = unreal + real
                    col     = "green" if total >= 0 else "red"
                    pos_summary = "  ".join(
                        f"{s}:[{('green' if p.get('unrealized_pnl',0)>=0 else 'red')}]"
                        f"{p.get('pct_change',0):+.1f}%[/]"
                        for s, p in self.positions.items()
                    )
                    console.print(
                        f"[dim]{ist_now().strftime('%H:%M:%S')}[/dim]  "
                        f"P&L  Realized:[{col}]₹{real:+.0f}[/{col}]  "
                        f"Unrealized:[{col}]₹{unreal:+.0f}[/{col}]  "
                        f"Net:[{col}]₹{total:+.0f}[/{col}]   {pos_summary}")

                # Every 3rd tick: detect manual trades + load research + WATCH pool
                if tick % 3 == 0:
                    self._detect_manual_trades(imap)
                    self.load_research()
                    if len(self.positions) < MAX_POSITIONS:
                        if self.research:
                            self.queue_trades(imap)
                        # Also check WATCH pool for entry triggers
                        if self.watch_pool:
                            self.monitor_watch_pool(imap)

                # Every 6th tick: refresh capital
                if tick % 6 == 0:
                    self.total_cap = self.get_live_capital()

                # EOD check
                self.check_eod()

                # Rescan flag from mobile
                if self.rescan_flag.is_set():
                    self.rescan_flag.clear()
                    console.print("[cyan]🔄 Mobile triggered rescan — update report file to reload.[/cyan]")

                # Full portfolio table every 6 ticks (~1 min, was 30 ticks / 5 min)
                if tick % 6 == 0 and self.positions and RICH:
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

    def _print_dashboard(self):
        if not RICH: return
        t = Table(title=f"📊 PORTFOLIO — {ist_now().strftime('%H:%M:%S')} IST",
                  box=box.SIMPLE, title_style="bold cyan")
        t.add_column("Symbol", style="bold"); t.add_column("Qty", justify="right")
        t.add_column("Entry", justify="right"); t.add_column("LTP", justify="right")
        t.add_column("P&L", justify="right"); t.add_column("%", justify="right")
        t.add_column("SL", justify="right"); t.add_column("TGT", justify="right")

        for sym, pos in self.positions.items():
            pnl = pos.get("unrealized_pnl",0)
            pct = pos.get("pct_change",0)
            col = "green" if pnl >= 0 else "red"
            t.add_row(sym, str(pos["qty"]),
                      f"₹{pos['entry_price']:.2f}",
                      f"₹{pos['current_price']:.2f}",
                      f"[{col}]₹{pnl:.2f}[/{col}]",
                      f"[{col}]{pct:+.2f}%[/{col}]",
                      f"₹{pos['sl']:.2f}",
                      f"₹{pos['target']:.2f}")
        console.print(t)

        sess_pnl = self.session["realized_pnl"]
        unreal   = sum(p.get("unrealized_pnl",0) for p in self.positions.values())
        col = "green" if (sess_pnl + unreal) >= 0 else "red"
        console.print(f"Session: Realized [{col}]₹{sess_pnl:.2f}[/{col}] | "
                      f"Unrealized [{col}]₹{unreal:.2f}[/{col}] | "
                      f"Brokerage ₹{self.session['brokerage']:.2f}")

    def _print_session_summary(self):
        sess = self.session
        console.print(f"\n[bold]═══ SESSION SUMMARY ═══[/bold]")
        console.print(f"  Trades : {sess['total_trades']}")
        console.print(f"  Wins   : {sess['wins']} | Losses: {sess['losses']}")
        wr = sess['wins']/sess['total_trades']*100 if sess['total_trades'] > 0 else 0
        console.print(f"  Win%   : {wr:.1f}%")
        console.print(f"  Realized P&L : ₹{sess['realized_pnl']:.2f}")
        console.print(f"  Brokerage    : ₹{sess['brokerage']:.2f}")
        console.print(f"  Net P&L      : ₹{sess['realized_pnl'] - sess['brokerage']:.2f}")

# ═══════════════════════════════════════════════════════════════════════
#  ENTRY POINT
# ═══════════════════════════════════════════════════════════════════════
if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="NEXUS ALPHA EXECUTOR v5.3")
    parser.add_argument("--mode", type=int, default=MODE_SEMI_AUTO,
                        help="0=Manual, 1=Semi-Auto (default), 2=Full-Auto")
    args = parser.parse_args()

    if RICH:
        console.print(Panel.fit(
            "[bold cyan]NEXUS ALPHA EXECUTOR v5.3[/bold cyan]\n"
            "[dim]Agentic | Mobile Dashboard | Multi-Stock Portfolio[/dim]\n"
            "[dim]Pyramid Adds | Partial Exits | ATR Trailing[/dim]",
            border_style="cyan", padding=(1,4)))
    else:
        print("🟢 NEXUS ALPHA EXECUTOR v5.3")

    ex = NexusExecutor()
    ex.auto_mode = args.mode
    ex.run()