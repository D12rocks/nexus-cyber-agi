"""
NEXUS ALPHA — core/ipc.py
Atomic JSON read/write between researcher and executor.
Uses tmp-file + os.replace() — POSIX-atomic, never produces corrupt reads.
"""

import json
import os
import time
import hashlib
from pathlib import Path
from typing import Any, Optional

SCHEMA_VERSION = 4


def write_atomic(path: Path, data: dict) -> None:
    """Write JSON atomically. Executor never reads a half-written file."""
    data["schema_version"] = SCHEMA_VERSION
    data["written_at"]     = time.time()
    tmp = Path(str(path) + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, default=str))
    os.replace(tmp, path)           # atomic on Linux + macOS


def read_safe(path: Path, max_age_sec: int = 600) -> Optional[dict]:
    """
    Read and validate a JSON file written by write_atomic.
    Returns None if the file is missing, corrupt, wrong schema, or too old.
    """
    try:
        raw  = path.read_text()
        data = json.loads(raw)
        if data.get("schema_version") != SCHEMA_VERSION:
            return None
        age = time.time() - data.get("written_at", 0)
        if age > max_age_sec:
            return None
        return data
    except (FileNotFoundError, json.JSONDecodeError, KeyError):
        return None


def checksum(data: dict) -> str:
    """SHA-256 of the serialised dict — detect mid-cycle changes."""
    raw = json.dumps(data, sort_keys=True, default=str).encode()
    return hashlib.sha256(raw).hexdigest()[:16]


# ── Typed helpers ─────────────────────────────────────────────────────────────

def write_report(path: Path, candidates: list, meta: dict) -> None:
    """Researcher → Executor: list of ranked candidates."""
    write_atomic(path, {
        "candidates": candidates,
        "meta":       meta,
    })


def read_report(path: Path) -> Optional[dict]:
    return read_safe(path, max_age_sec=400)   # ~6.5 minutes; one cycle window


def write_state(path: Path, positions: dict, session: dict) -> None:
    """Executor → Dashboard: live positions and session summary."""
    write_atomic(path, {
        "positions": positions,
        "session":   session,
    })


def read_state(path: Path) -> Optional[dict]:
    return read_safe(path, max_age_sec=60)
