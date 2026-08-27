import os
import json
import asyncio
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request
from fastapi.middleware.cors import CORSMiddleware
import pathlib
from typing import List

BASE_DIR = pathlib.Path(__file__).parent.parent
STATE_FILE = str(BASE_DIR / "data" / "nexus_pro_state.json")
COMMAND_FILE = str(BASE_DIR / "data" / "nexus_command.json")

app = FastAPI(title="Nexus AGI Neural Link")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class ConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        self.active_connections.remove(websocket)

    async def broadcast(self, message: dict):
        for connection in self.active_connections:
            try:
                await connection.send_json(message)
            except:
                pass

manager = ConnectionManager()

@app.get("/api/state")
def get_state():
    """Fallback REST endpoint for initial load."""
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r") as f:
                return json.load(f)
        except Exception as e:
            return {"error": str(e)}
    return {"status": "INITIALIZING"}

@app.post("/api/command")
async def post_command(request: Request):
    """Receive commands from the Cyberpunk UI and write to Command Bridge."""
    data = await request.json()
    action = data.get("action")
    if action:
        try:
            with open(COMMAND_FILE, "w") as f:
                json.dump({"action": action, "timestamp": os.times()[4]}, f)
            return {"status": "SUCCESS", "message": f"Command {action} sent to AGI Brain"}
        except Exception as e:
            return {"status": "ERROR", "message": str(e)}
    return {"status": "ERROR", "message": "No action provided"}

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    last_modified = 0
    try:
        while True:
            # Sub-millisecond JSON state watching
            if os.path.exists(STATE_FILE):
                mtime = os.path.getmtime(STATE_FILE)
                if mtime > last_modified:
                    last_modified = mtime
                    try:
                        with open(STATE_FILE, "r") as f:
                            state = json.load(f)
                        await websocket.send_json(state)
                    except Exception as e:
                        pass
            await asyncio.sleep(0.05) # 50ms pulse
    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception as e:
        print(f"WebSocket Error: {e}")
        manager.disconnect(websocket)

from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

# Mount the static React build if it exists
frontend_dist = BASE_DIR / "frontend" / "dist"
if frontend_dist.exists():
    app.mount("/assets", StaticFiles(directory=str(frontend_dist / "assets")), name="assets")

    @app.get("/")
    @app.get("/{catchall:path}")
    def serve_frontend(catchall: str = ""):
        # Do NOT return index.html for API or WS routes
        if catchall.startswith("api/") or catchall.startswith("ws"):
            return {"detail": "Not Found"}
        return FileResponse(str(frontend_dist / "index.html"))

if __name__ == "__main__":
    import uvicorn
    # Make sure websockets dependency is installed via pip install websockets
    uvicorn.run(app, host="0.0.0.0", port=8010)
