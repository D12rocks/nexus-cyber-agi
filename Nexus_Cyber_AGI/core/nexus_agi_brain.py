import os
import json
import time
import threading
import traceback
from datetime import datetime, timezone, timedelta
import pathlib
import sys
import socket

# Prevent infinite hangs on network calls (yfinance, requests, gemini)
socket.setdefaulttimeout(45)

BASE_DIR = pathlib.Path(__file__).parent.parent
sys.path.append(str(BASE_DIR.parent))
STATE_FILE = str(BASE_DIR / "data" / "nexus_pro_state.json")
COMMAND_FILE = str(BASE_DIR / "data" / "nexus_command.json")

# Ensure data directory exists
os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
MAX_DAILY_DRAWDOWN = -150.0
PROFIT_LOCK_TRIGGER = 0.15
MAX_TRADES_PER_DAY = 6

class NexusAGIBrain:
    def __init__(self):
        self.state = {
            "status": "BOOTING",
            "daily_pnl": 0.0,
            "trades_today": 0,
            "kill_switch_active": False,
            "open_positions": {},
            "closed_positions": [],
            "live_signals": [],
            "logs": {
                "researcher": [],
                "executor": []
            },
            "last_updated": self._now()
        }
        self.lock = threading.Lock()
        self.load_state()

    def _now(self):
        return (datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)).isoformat()

    def save_state(self, force=False):
        """Debounced state save to prevent disk thrashing (max 1 write/sec)."""
        with self.lock:
            now = time.time()
            if not force and getattr(self, '_last_save_time', 0) > now - 1.0:
                self._save_pending = True
                return
            self._last_save_time = now
            self._save_pending = False
            self.state["last_updated"] = self._now()
            
            # Serialize Position objects for JSON
            state_to_save = self.state.copy()
            state_to_save["open_positions"] = {k: (v.to_dict() if hasattr(v, 'to_dict') else v) 
                                             for k, v in self.state["open_positions"].items()}
            
            tmp = STATE_FILE + ".tmp"
            try:
                with open(tmp, "w") as f:
                    json.dump(state_to_save, f, indent=4)
                os.replace(tmp, STATE_FILE)
            except Exception as e:
                print(f"[Brain] State save failed: {e}")

    def load_state(self):
        if os.path.exists(STATE_FILE):
            try:
                with open(STATE_FILE, "r") as f:
                    data = json.load(f)
                    last_time = datetime.fromisoformat(data.get("last_updated", self._now()))
                    now_time = datetime.fromisoformat(self._now())
                    if last_time.date() < now_time.date():
                        self.reset_for_new_day()
                    else:
                        self.state = data
            except:
                pass

    def reset_for_new_day(self):
        self.state["daily_pnl"] = 0.0
        self.state["trades_today"] = 0
        self.state["kill_switch_active"] = False
        self.state["closed_positions"] = []
        self.state["live_signals"] = []
        self.state["logs"] = {"researcher": [], "executor": []}
        self.save_state()

    def push_log(self, agent, message):
        """Pushes a log to the respective agent buffer."""
        print(message) # Keep printing to stdout for local terminal
        with self.lock:
            if "logs" not in self.state:
                self.state["logs"] = {"researcher": [], "executor": []}
            if agent in self.state["logs"]:
                timestamp = datetime.now().strftime("%H:%M:%S")
                self.state["logs"][agent].append(f"[{timestamp}] {message}")
                self.state["logs"][agent] = self.state["logs"][agent][-50:] # Keep last 50
        self.save_state()

    def update_kpis(self, daily_pnl: float, trades_today: int, open_positions: dict, closed_positions: list = None,
                    funds: float = 0.0, margin_used: float = 0.0, net_pnl: float = 0.0, brokerage_est: float = 0.0):
        """Called by Executor to sync state for the Frontend"""
        with self.lock:
            self.state["daily_pnl"] = daily_pnl
            self.state["trades_today"] = trades_today
            self.state["open_positions"] = open_positions
            self.state["funds"] = funds
            self.state["margin_used"] = margin_used
            self.state["net_pnl"] = net_pnl
            self.state["brokerage_est"] = brokerage_est
            if closed_positions is not None:
                self.state["closed_positions"] = closed_positions
        self.save_state()

    def set_researcher_status(self, status: str):
        with self.lock:
            self.state["researcher_status"] = status
        self.save_state()
    def update_pnl(self, realized_pnl):
        with self.lock:
            self.state["daily_pnl"] += realized_pnl
            if self.state["daily_pnl"] <= MAX_DAILY_DRAWDOWN:
                self.state["kill_switch_active"] = True
                self.state["status"] = "KILLED_BY_DRAWDOWN"
        self.save_state()

    def can_trade(self):
        with self.lock:
            if self.state["status"] == "PAUSED":
                return False, "AGI is manually PAUSED."
            if self.state["kill_switch_active"]:
                return False, "Kill switch active due to daily drawdown."
            if self.state["trades_today"] >= MAX_TRADES_PER_DAY:
                return False, "Max trades for the day reached."
            return True, "All systems GO."

    def log_trade(self, symbol, pnl):
        with self.lock:
            self.state["trades_today"] += 1
        self.update_pnl(pnl)

    def update_signal(self, signal):
        with self.lock:
            self.state["live_signals"].insert(0, signal)
            self.state["live_signals"] = self.state["live_signals"][:10]
        self.save_state()

    def set_status(self, status):
        with self.lock:
            self.state["status"] = status
        self.save_state()

def command_listener(brain):
    """Listens for UI commands via the COMMAND_FILE bridge."""
    last_command_time = os.path.getmtime(COMMAND_FILE) if os.path.exists(COMMAND_FILE) else 0
    while True:
        try:
            if os.path.exists(COMMAND_FILE):
                mtime = os.path.getmtime(COMMAND_FILE)
                if mtime > last_command_time:
                    last_command_time = mtime
                    with open(COMMAND_FILE, "r") as f:
                        cmd = json.load(f)
                    action = cmd.get("action")
                    if action == "KILL":
                        print("\n🚨🚨 [COMMAND BRIDGE] EMERGENCY KILL SIGNAL RECEIVED 🚨🚨")
                        brain.set_status("KILLED_BY_USER")
                        with brain.lock:
                            brain.state["kill_switch_active"] = True
                        # Force save immediately
                        brain.save_state(force=True)
                    elif action == "PAUSE":
                        print("\n⏸️ [COMMAND BRIDGE] PAUSE SIGNAL RECEIVED")
                        brain.set_status("PAUSED")
                        brain.save_state(force=True)
                    elif action == "RESUME":
                        print("\n▶️ [COMMAND BRIDGE] RESUME SIGNAL RECEIVED")
                        brain.set_status("ACTIVE")
                        with brain.lock:
                            brain.state["kill_switch_active"] = False
                        brain.save_state(force=True)
        except Exception as e:
            pass
        time.sleep(1)


def watchdog_wrapper(target_func, name):
    """Self-healing thread wrapper"""
    while True:
        try:
            print(f"🛡️ [Watchdog] Starting {name} Thread...")
            target_func()
        except Exception as e:
            print(f"💥 [Watchdog] {name} CRASHED: {e}")
            traceback.print_exc()
            print(f"🛡️ [Watchdog] Respawning {name} in 5 seconds...")
            time.sleep(5)

def start_static_ip_proxy():
    print("🌐 Automatically checking/starting Static IP Proxy Tunnel...")
    try:
        import subprocess
        proxy_script = str(BASE_DIR.parent / "start_static_ip.sh")
        if os.path.exists(proxy_script):
            subprocess.Popen(
                ["bash", proxy_script],
                cwd=str(BASE_DIR.parent),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )
            time.sleep(3) # Give tunnel time to establish
            print("✅ Static IP Tunnel automatically engaged.")
    except Exception as e:
        print(f"⚠️ Failed to auto-start proxy: {e}")

def start_telemetry_backend():
    print("🌐 Automatically checking/starting Telemetry Backend (Port 8010)...")
    try:
        import subprocess
        import socket
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        result = sock.connect_ex(('127.0.0.1', 8010))
        sock.close()
        if result == 0:
            print("✅ Telemetry Backend already running.")
            return
        
        backend_script = str(BASE_DIR / "api" / "nexus_backend.py")
        if os.path.exists(backend_script):
            subprocess.Popen(
                [sys.executable, backend_script],
                cwd=str(BASE_DIR),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )
            time.sleep(1)
            print("✅ Telemetry Backend automatically started.")
    except Exception as e:
        print(f"⚠️ Failed to auto-start backend: {e}")

if __name__ == "__main__":
    from nexus_pro_researcher import ResearcherAgent
    from nexus_pro_executor import ExecutorAgent
    
    print(f"🧠 Nexus AGI Brain Booting. Kill Switch: ₹{MAX_DAILY_DRAWDOWN}. Max Trades: {MAX_TRADES_PER_DAY}.")
    start_static_ip_proxy()
    start_telemetry_backend()

    brain = NexusAGIBrain()
    brain.set_status("ACTIVE")
    
    researcher = ResearcherAgent(brain)
    executor = ExecutorAgent(brain)
    
    t1 = threading.Thread(target=watchdog_wrapper, args=(researcher.run_loop, "Researcher"), daemon=True)
    t2 = threading.Thread(target=watchdog_wrapper, args=(executor.run_loop, "Executor"), daemon=True)
    
    from nexus_super_monitor import run_loop as supervisor_run_loop
    t3 = threading.Thread(target=watchdog_wrapper, args=(lambda: supervisor_run_loop(brain), "Supervisor"), daemon=True)
    
    t4 = threading.Thread(target=command_listener, args=(brain,), daemon=True)
    
    t1.start()
    t2.start()
    t3.start()
    t4.start()
    
    print("✅ All Agentic Threads Started with Self-Healing Watchdogs and Command Bridge.")
    
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("🛑 Nexus AGI Shutting Down.")
        brain.set_status("OFFLINE")
