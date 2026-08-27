import os
import json
import time
import asyncio
import threading
import socketio
from fastapi import FastAPI, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from datetime import datetime

# Import our direct manager
import sys
sys.path.append("../../")
from nexus_alpha.research.upstox_manager import UpstoxManager

app = FastAPI()
sio = socketio.AsyncServer(async_mode='asgi', cors_allowed_origins="*")
socket_app = socketio.ASGIApp(sio, app)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

STATE_FILE = "../../nexus_state.json"
MYTHOS_MEMORY_FILE = "../../nexus_alpha/research/nexus_mythos_memory.json"
upstox = UpstoxManager()

@app.get("/api/health")
async def health():
    return {"status": "healthy", "timestamp": datetime.now().isoformat()}

@app.get("/api/state")
async def get_state():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r") as f:
            return json.load(f)
    return {"error": "State file not found"}

@app.get("/api/mythos_memory")
async def get_mythos_memory():
    if os.path.exists(MYTHOS_MEMORY_FILE):
        with open(MYTHOS_MEMORY_FILE, "r") as f:
            return json.load(f)
    return {}

@app.post("/api/flatten")
async def flatten_all():
    """Directly calls Upstox to close all positions."""
    positions = upstox.get_positions()
    results = []
    for pos in positions:
        if int(pos.quantity) != 0:
            txn = "SELL" if int(pos.quantity) > 0 else "BUY"
            res = upstox.place_order(
                symbol=pos.instrument_token,
                qty=abs(int(pos.quantity)),
                transaction_type=txn,
                order_type="MARKET",
                product=pos.product
            )
            results.append({"symbol": pos.trading_symbol, "result": res})
    return {"status": "flatten_initiated", "results": results}

@app.post("/api/kill")
async def emergency_kill():
    """Kill researcher and executor processes."""
    # This would typically send a signal to a supervisor or kill PIDs
    # For now, we'll write a 'kill' flag to state
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r") as f:
            state = json.load(f)
        state["emergency_stop"] = True
        with open(STATE_FILE, "w") as f:
            json.dump(state, f)
    return {"status": "kill_signal_sent"}

async def background_broadcaster():
    """Polls state and broadcasts to all connected clients."""
    last_mtime = 0
    while True:
        try:
            if os.path.exists(STATE_FILE):
                mtime = os.path.getmtime(STATE_FILE)
                if mtime > last_mtime:
                    with open(STATE_FILE, "r") as f:
                        state = json.load(f)
                    await sio.emit('state_update', state)
                    last_mtime = mtime
            await asyncio.sleep(1)
        except Exception as e:
            print(f"Broadcaster error: {e}")
            await asyncio.sleep(2)

@app.on_event("startup")
async def startup_event():
    asyncio.create_task(background_broadcaster())

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(socket_app, host="0.0.0.0", port=8000)
