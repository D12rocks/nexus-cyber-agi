#!/usr/bin/env python3
"""
NEXUS SIMULATION ENGINE
=======================
Generates synthetic market data and signals for testing the executor
without needing live API data or AI credits.
"""

import random as _random
import json
import os
import time
from datetime import datetime, timezone, timedelta
from rich.console import Console

console = Console()
REPORT_FILE = "nutana_alpha_report.json"

_SIM_UNIVERSE = {
    "OLAELEC":    37.45,  "PCBL":       294.27, "ANANTRAJ":   513.05,
    "ESCORTS":    3334.50, "PNBHOUSING": 991.75, "PIRAMALFIN": 1862.80,
    "SOBHA":      1412.70, "WELCORP":    1212.65, "ACE":        931.20,
}
_SIM_PRICES = dict(_SIM_UNIVERSE)

def _sim_tick(symbol):
    old = _SIM_PRICES[symbol]
    pct = _random.gauss(0, 0.009)
    new = round(max(old * 0.88, min(old * 1.12, old * (1 + pct))), 2)
    _SIM_PRICES[symbol] = new
    return new, pct

try:
    from research.nexus_config import *
    from research.nexus_cost_engine import *
except ImportError:
    from nexus_config import *
    from nexus_cost_engine import *

def _sim_signal(symbol, price, pct, regime="SIDEWAYS"):
    atr      = price * _random.uniform(0.008, 0.022)
    vol      = round(_random.uniform(0.7, 7.0), 2)
    rsi      = _random.uniform(22, 78)
    obv      = _random.choice(["UP","UP","DOWN"])
    score    = 6.5
    
    # Simple strategy mapping
    strategy = "MEAN_REVERSION"
    if vol > 2.5: strategy = "BB_BREAKOUT"
    elif pct > 0.01: strategy = "HMA_MOMENTUM"
    
    a = {
        "symbol": symbol, "current_price": price, "price": price,
        "ai_score": score, "risk_reward_ratio": 1.5,
        "stop_loss_price": round(price - 1.5*atr, 2),
        "atr": round(atr, 2), "vol_surge": vol,
        "pct_change": round(pct*100, 2), "rsi_7": round(rsi, 1),
        "obv": obv,
        "targets": {"t1": round(price+atr,2), "t2": round(price+2*atr,2), "t3": round(price+3*atr,2)},
        "strategy_family": strategy,
        "regime_tag": regime,
        "freshness": datetime.now().isoformat()
    }
    
    # Calculate EV
    ev_data = calc_expected_value(a)
    a["ev_data"] = ev_data
    a["net_ev"] = ev_data["net_ev"]
    a["action"] = "BUY" if ev_data["is_viable"] and score >= 6.0 else "WATCH"
    
    return a

try:
    from research.nexus_trade_journal import log_trade_event
except ImportError:
    from nexus_trade_journal import log_trade_event

def run_sim_mode(cycle_secs=30, loop_mins=60):
    """Run simulation researcher — realistic random walk, no API calls."""
    console.print("[bold cyan]🎲 SIM MODE ACTIVE — Generating synthetic market data[/bold cyan]")
    console.print(f"[dim]   Cycle: {cycle_secs}s | Universe: {len(_SIM_UNIVERSE)} stocks[/dim]\n")
    
    cycle = 0
    while True:
        cycle += 1
        now = datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)
        console.print(f"[bold]━━━ SIM CYCLE #{cycle} ━━━ {now.strftime('%H:%M:%S')}[/bold]")
        
        buys, watches, all_s = [], [], []
        regimes = ["TRENDING_UP", "TRENDING_DOWN", "SIDEWAYS", "VOLATILE_EXPANSION", "COMPRESSED_LOW_VOL"]
        regime = _random.choice(regimes)
        vix = round(_random.uniform(16, 25), 2)
        console.print(f"  [cyan]Market Regime: {regime} | VIX: {vix}[/cyan]")
        
        for sym in _SIM_UNIVERSE:
            price, pct = _sim_tick(sym)
            sig = _sim_signal(sym, price, pct, regime=regime)
            all_s.append(sig)
            if sig["action"] == "BUY":
                buys.append(sig)
                console.print(f"  [green]🔥 BUY: {sym} @ ₹{price:.2f} | EV:₹{sig['net_ev']} | Strat:{sig['strategy_family']}[/green]")
                # Journal the sim signal
                log_trade_event("SIGNAL_GENERATED", {
                    "symbol": sym, "action": "BUY", 
                    "price": price, "net_ev": sig['net_ev'],
                    "regime": regime, "strategy": sig['strategy_family'],
                    "sim": True
                })
            else:
                watches.append(sig)
                console.print(f"  [dim]👁  WATCH: {sym} @ ₹{price:.2f} | AI:{sig['ai_score']}[/dim]")
        
        report = {
            "cycle": cycle,
            "timestamp": now.isoformat(),
            "trading_mode": "SIM_PAPER",
            "vix": vix,
            "sim_mode": True,
            "buy_candidates": buys,
            "sell_candidates": [],
            "watch_list": watches,
            "all_stocks": all_s,
        }
        
        with open(REPORT_FILE, "w") as f:
            json.dump(report, f, indent=2)
            
        console.print(f"  [bold green]✅ {len(buys)} BUY | {len(watches)} WATCH → {REPORT_FILE}[/bold green]")
        time.sleep(cycle_secs)

if __name__ == "__main__":
    run_sim_mode()
