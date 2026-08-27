#!/usr/bin/env python3
"""
NEXUS SUPERVISORY AGENT
=======================
Monitors margin utilization, live leverage, and goal progress (₹1000 daily target).
"""
import time
import json
import os
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATE_FILE = os.path.join(BASE_DIR, "nexus_state.json")
SESSION_FILE = os.path.join(BASE_DIR, ".nexus_session_stats")

# Configuration Targets
TARGET_PROFIT = 1000.0
ACCOUNT_CAPITAL = 10000.0
MARGIN_MULTIPLIER = 5.0
MAX_BUYING_POWER = ACCOUNT_CAPITAL * MARGIN_MULTIPLIER

def get_state():
    try:
        with open(STATE_FILE, "r") as f:
            return json.load(f)
    except:
        return {}

def get_session():
    try:
        with open(SESSION_FILE, "r") as f:
            return json.load(f)
    except:
        return {"pnl": 0.0, "trades": 0}

def run_loop(brain=None):
    if brain:
        brain.push_log("supervisor", "👁️‍🗨️ [Supervisor] Agent Booting... Tracking ₹1K Daily Goal.")
    
    last_printed_deployed = -1
    last_printed_pnl = -1
    
    while True:
        try:
            state = get_state()
            session = get_session()
            
            positions = state.get("positions", {})
            realized_pnl = session.get("pnl", 0.0)
            
            total_deployed = 0.0
            
            for sym, pos in positions.items():
                qty = pos.get("qty", 0)
                entry = pos.get("entry_price", 0.0)
                deployed = qty * entry
                total_deployed += deployed
                
            margin_used_pct = (total_deployed / MAX_BUYING_POWER) * 100 if MAX_BUYING_POWER else 0
            progress_pct = (realized_pnl / TARGET_PROFIT) * 100 if TARGET_PROFIT else 0
            
            if total_deployed != last_printed_deployed or abs(realized_pnl - last_printed_pnl) > 0.01:
                if brain:
                    brain.push_log("supervisor", f"💥 Leverage Utilization: ₹{total_deployed:.2f} / ₹{MAX_BUYING_POWER:.0f} ({margin_used_pct:.1f}%)")
                    brain.push_log("supervisor", f"🎯 Daily Goal Progress: ₹{realized_pnl:.2f} / ₹{TARGET_PROFIT:.0f} ({progress_pct:.1f}%)")
                else:
                    print(f"Leverage: ₹{total_deployed:.2f} | Goal Progress: ₹{realized_pnl:.2f}")
                
                last_printed_deployed = total_deployed
                last_printed_pnl = realized_pnl
                
        except Exception as e:
            if brain:
                brain.push_log("supervisor", f"⚠️ Error in supervisor: {e}")
                
        time.sleep(10)

if __name__ == "__main__":
    run_loop()
