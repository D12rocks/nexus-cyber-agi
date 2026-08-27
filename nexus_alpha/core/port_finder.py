"""
NEXUS ALPHA — core/port_finder.py
Finds the first free port in the configured range.
Explicitly avoids 18 known reserved/conflicting ports.
"""

import socket
import qrcode
import io
import sys

from core.config import PORT_RANGE_START, PORT_RANGE_END

# Ports to NEVER use regardless of availability
RESERVED_PORTS = {
    80,    # HTTP
    443,   # HTTPS
    3000,  # React dev / Grafana
    3306,  # MySQL
    5000,  # OpenAlgo (we need this free for OpenAlgo itself)
    5001,  # AirPlay (macOS)
    5432,  # PostgreSQL
    5900,  # VNC
    6006,  # TensorBoard
    6379,  # Redis
    8000,  # Django / common dev
    8080,  # Common HTTP alt
    8443,  # HTTPS alt
    8501,  # Streamlit
    8888,  # Jupyter
    9000,  # SonarQube / common
    9200,  # Elasticsearch
    27017, # MongoDB
}


def _is_port_free(port: int) -> bool:
    if port in RESERVED_PORTS:
        return False
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def find_safe_port() -> int:
    for port in range(PORT_RANGE_START, PORT_RANGE_END + 1):
        if _is_port_free(port):
            return port
    raise RuntimeError(
        f"No free port found in range {PORT_RANGE_START}–{PORT_RANGE_END}. "
        "Kill any stale Nexus processes and retry."
    )


def get_local_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"


def print_startup_banner(port: int, paper: bool = False) -> None:
    local_ip  = get_local_ip()
    local_url = f"http://127.0.0.1:{port}"
    lan_url   = f"http://{local_ip}:{port}"
    mode_tag  = " [PAPER TRADING]" if paper else " [LIVE]"

    print("\n" + "═" * 56)
    print(f"  NEXUS ALPHA  {mode_tag}")
    print("═" * 56)
    print(f"  Dashboard  → {local_url}")
    print(f"  Phone/LAN  → {lan_url}")
    print("─" * 56)

    # ASCII QR code for phone access
    try:
        qr = qrcode.QRCode(border=1)
        qr.add_data(lan_url)
        qr.make(fit=True)
        f = io.StringIO()
        qr.print_ascii(out=f)
        for line in f.getvalue().splitlines():
            print("  " + line)
    except ImportError:
        print(f"  pip install qrcode to see QR code")

    print("═" * 56 + "\n")
