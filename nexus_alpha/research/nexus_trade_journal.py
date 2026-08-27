import json
import os
from datetime import datetime

JOURNAL_FILE = "nexus_trade_journal.json"

def log_trade_event(event_type, data):
    """
    Logs an event to the persistent trade journal.
    event_type: "SIGNAL_GENERATED", "ORDER_PLACED", "TRADE_CLOSED", "REJECTED"
    """
    journal = []
    if os.path.exists(JOURNAL_FILE):
        try:
            with open(JOURNAL_FILE, "r") as f:
                journal = json.load(f)
        except:
            journal = []
    
    entry = {
        "timestamp": datetime.now().isoformat(),
        "event_type": event_type,
        "data": data
    }
    
    journal.append(entry)
    
    # Keep last 1000 entries
    if len(journal) > 1000:
        journal = journal[-1000:]
        
    try:
        tmp_file = JOURNAL_FILE + ".tmp"
        with open(tmp_file, "w") as f:
            json.dump(journal, f, indent=2)
        os.replace(tmp_file, JOURNAL_FILE)
    except Exception as e:
        print(f"Failed to write journal: {e}")

def get_recent_trades(limit=10):
    if not os.path.exists(JOURNAL_FILE): return []
    try:
        with open(JOURNAL_FILE, "r") as f:
            journal = json.load(f)
            return [j for j in journal if j["event_type"] == "TRADE_CLOSED"][-limit:]
    except: return []

def analyze_performance():
    if not os.path.exists(JOURNAL_FILE): return {}
    try:
        with open(JOURNAL_FILE, "r") as f:
            journal = json.load(f)
            closed = [j["data"] for j in journal if j["event_type"] == "TRADE_CLOSED"]
            if not closed: return {}
            
            wins = [c for c in closed if c.get("pnl", 0) > 0]
            losses = [c for c in closed if c.get("pnl", 0) <= 0]
            
            total_pnl = sum(c.get("pnl", 0) for c in closed)
            
            return {
                "total_trades": len(closed),
                "win_rate": round(len(wins) / len(closed) * 100, 2),
                "total_pnl": round(total_pnl, 2),
                "avg_win": round(sum(c.get("pnl", 0) for c in wins) / len(wins), 2) if wins else 0,
                "avg_loss": round(sum(c.get("pnl", 0) for c in losses) / len(losses), 2) if losses else 0
            }
    except: return {}
