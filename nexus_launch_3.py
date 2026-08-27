import os
import sys
import subprocess
import time
import webbrowser
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

def launch():
    print("""
    ⚡ NEXUS ALPHA v5.0 — THE SINGULARITY
    ══════════════════════════════════════
    Initializing WebSocket Bridge Server...
    """)

    # 1. Kill any existing instances of the bridge or anything on 8080
    try:
        # Kill by port
        import subprocess
        subprocess.run(["lsof", "-ti", ":8080", "|", "xargs", "kill", "-9"], shell=True, stderr=subprocess.DEVNULL)
        subprocess.run(["pkill", "-f", "nexus_bridge_server.py"], stderr=subprocess.DEVNULL)
    except:
        pass

    # 2. Start the Backend Bridge Server
    venv_python = str(BASE_DIR / ".venv/bin/python3")
    env = os.environ.copy()
    server_proc = subprocess.Popen(
        [venv_python, str(BASE_DIR / "nexus_bridge_server.py")],
        cwd=str(BASE_DIR),
        env=env
    )

    print("    [1/2] ✅ Bridge Server starting on port 8080...")
    time.sleep(3)

    # 3. Open the Dashboard in the Browser
    ui_path = "file://" + str(BASE_DIR / "nexus_ui/index.html")
    print(f"    [2/2] ✅ Launching Premium Dashboard: {ui_path}")
    
    webbrowser.open(ui_path)

    print("""
    ══════════════════════════════════════
    SYSTEM READY. 
    Use the Toggles in your browser to 
    control the Research & Execution.
    
    (Press Ctrl+C to stop the bridge server)
    """)

    try:
        server_proc.wait()
    except KeyboardInterrupt:
        print("\nStopping Nexus Bridge Server...")
        server_proc.terminate()

if __name__ == "__main__":
    launch()
