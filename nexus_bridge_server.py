import os
import sys
import time
import json
import asyncio
import subprocess
import threading
import requests
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Set
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

# ═══════════════════════════════════════════════════════════════════
#  CONFIG & CORE PATHS
# ═══════════════════════════════════════════════════════════════════
BASE_DIR = Path(__file__).resolve().parent
OPENALGO_BASE = "http://127.0.0.1:5001"

def get_env_var(key, default=""):
    try:
        from dotenv import load_dotenv
        load_dotenv(BASE_DIR / "nexus_alpha/.env", override=True)
        return os.getenv(key, default)
    except: return default

OPENALGO_KEY = get_env_var("OPENALGO_API_KEY")
STATE_FILE   = BASE_DIR / "nexus_state.json"
REPORT_FILE  = BASE_DIR / "nutana_alpha_report.json"

# ═══════════════════════════════════════════════════════════════════
#  FASTAPI — THE SINGULARITY HUB v5.6
# ═══════════════════════════════════════════════════════════════════
app = FastAPI(title="Nexus Singularity Hub v5.6")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

class NexusSettings(BaseModel):
    research_new_terminal: bool = False
    execute_new_terminal: bool = False
    paper_mode: bool = False

# ═══════════════════════════════════════════════════════════════════
#  GLOBAL STATE
# ═══════════════════════════════════════════════════════════════════
_procs: Dict[str, subprocess.Popen] = {}
_clients: Set[WebSocket] = set()
_settings = NexusSettings()
_account_state = {"total_pnl": 0.0, "margin": 0.0, "status": "Stable", "last_sync": ""}
_lock = threading.Lock()

async def broadcast(message: dict):
    if not _clients: return
    dead_clients = set()
    for client in _clients:
        try:
            await client.send_json(message)
        except:
            dead_clients.add(client)
    for dc in dead_clients:
        _clients.remove(dc)

def log_and_broadcast(category: str, text: str):
    ts = datetime.now().strftime("%H:%M:%S")
    msg = {"type": "log", "category": category, "text": f"[{ts}] {text}"}
    try:
        if asyncio.get_event_loop().is_running():
            asyncio.run_coroutine_threadsafe(broadcast(msg), loop)
    except: pass

# ═══════════════════════════════════════════════════════════════════
#  PROCESS MANAGEMENT (v5.6)
# ═══════════════════════════════════════════════════════════════════
def start_process(name: str):
    with _lock:
        if name in _procs and _procs[name].poll() is None: return

    log_and_broadcast("system", f"Initializing {name.upper()} workstation...")
    
    cmd = []
    if name == "tunnel":
        # Check if 5001 is already alive
        cmd = ["ssh", "-i", str(Path.home() / "Downloads/SSH Key Apr 15 2026.key"), 
               "-L", "5001:10.0.0.6:5001",
               "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null",
               "-o", "ServerAliveInterval=30", "-o", "ServerAliveCountMax=3",
               "-o", "ExitOnForwardFailure=yes", "-o", "TCPKeepAlive=yes",
               "-N", "ubuntu@140.245.9.0"]
    elif name == "researcher":
        cmd = [sys.executable, str(BASE_DIR / "nexus_alpha/research/nexus_super_researcher.py")]
    elif name == "executor":
        cmd = [sys.executable, str(BASE_DIR / "nexus_super_executor.py")]

    try:
        proc = subprocess.Popen(
            cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, bufsize=1, env=os.environ.copy(), cwd=str(BASE_DIR)
        )
        with _lock: _procs[name] = proc

        def stream_worker(p, cat):
            try:
                for line in iter(p.stdout.readline, ""):
                    log_and_broadcast(cat, line.strip())
            except: pass
        
        if name != "tunnel":
            threading.Thread(target=stream_worker, args=(proc, name), daemon=True).start()
        
        log_and_broadcast("system", f"Service {name} online.")
    except Exception as e:
        log_and_broadcast("system", f"ERROR: {e}")

# ═══════════════════════════════════════════════════════════════════
#  ROBUST ACCOUNT SYNC
# ═══════════════════════════════════════════════════════════════════
async def sync_loop():
    while True:
        try:
            r_pos = requests.post(f"{OPENALGO_BASE}/api/v1/positions", json={"apikey": OPENALGO_KEY}, timeout=3)
            r_funds = requests.post(f"{OPENALGO_BASE}/api/v1/funds", json={"apikey": OPENALGO_KEY}, timeout=3)
            
            if r_funds.status_code == 200:
                f_data = r_funds.json().get("data", {})
                day_pnl = float(f_data.get("day_pnl", f_data.get("realized_pnl", 0.0)))
                if day_pnl == 0 and r_pos.status_code == 200:
                    p_data = r_pos.json().get("data", [])
                    day_pnl = sum(float(p.get("pnl", 0.0)) for p in p_data)
                
                _account_state["total_pnl"] = day_pnl
                _account_state["margin"] = float(f_data.get("available_margin", 0.0))
                _account_state["last_sync"] = datetime.now().strftime("%H:%M:%S")

            await broadcast({"type": "account", "data": _account_state})
        except: pass
        await asyncio.sleep(2)

# ═══════════════════════════════════════════════════════════════════
#  OPERATIONS
# ═══════════════════════════════════════════════════════════════════
async def push_input(target: str, text: str):
    with _lock:
        if target in _procs:
            p = _procs[target]
            if p.poll() is None and p.stdin:
                p.stdin.write(text + "\n")
                p.stdin.flush()
                log_and_broadcast("system", f"INPUT -> {target}: {text}")

async def execute_control(name: str, action: str):
    if action == "start": start_process(name)
    elif action == "stop":
        with _lock:
            if name in _procs: 
                _procs[name].terminate()
                del _procs[name]

# ═══════════════════════════════════════════════════════════════════
#  FASTAPI ENDPOINTS
# ═══════════════════════════════════════════════════════════════════
@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    _clients.add(websocket)
    try:
        while True:
            data = await websocket.receive_text()
            msg = json.loads(data)
            if msg.get("type") == "input":
                await push_input(msg.get("name"), msg.get("text"))
            elif msg.get("type") == "control":
                await execute_control(msg.get("name"), msg.get("action"))
    except WebSocketDisconnect:
        _clients.remove(websocket)

@app.post("/api/v1/control")
async def rest_control(name: str, action: str):
    await execute_control(name, action)
    return {"status": "ok", "name": name, "action": action}

@app.post("/api/v1/input")
async def rest_input(name: str, text: str):
    await push_input(name, text)
    return {"status": "ok", "name": name, "text": text}

@app.get("/api/v1/status")
async def legacy_status():
    with _lock:
        services = {k: "Running" if v.poll() is None else "Stopped" for k, v in _procs.items()}
    return {"status": "Online", "account": _account_state, "services": services}

@app.on_event("startup")
async def startup_event():
    global loop
    loop = asyncio.get_event_loop()
    asyncio.create_task(sync_loop())

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8080, log_level="error")
