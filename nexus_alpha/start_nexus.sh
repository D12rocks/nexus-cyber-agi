#!/bin/bash
# NEXUS ALPHA — start_nexus.sh
# Run this every morning before 9:15 AM.
# Usage:
#   ./start_nexus.sh             # live mode
#   ./start_nexus.sh --paper     # paper trading
#   ./start_nexus.sh --research-only  # researcher only

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

PAPER_FLAG=""
EXTRA_FLAGS=""
for arg in "$@"; do
  case "$arg" in
    --paper)         PAPER_FLAG="--paper" ;;
    --research-only) EXTRA_FLAGS="$EXTRA_FLAGS --research-only" ;;
    --no-dashboard)  EXTRA_FLAGS="$EXTRA_FLAGS --no-dashboard" ;;
  esac
done

echo ""
echo "╔══════════════════════════════════════════╗"
echo "║         NEXUS ALPHA  Pre-flight          ║"
echo "╚══════════════════════════════════════════╝"
echo ""

# ── Python version check ──────────────────────────────────────────────────────
PYTHON=$(which python3 || which python)
PY_VER=$($PYTHON --version 2>&1 | awk '{print $2}')
MAJOR=$(echo $PY_VER | cut -d. -f1)
MINOR=$(echo $PY_VER | cut -d. -f2)
if [ "$MAJOR" -lt 3 ] || [ "$MINOR" -lt 10 ]; then
  echo "✗ Python 3.10+ required (found $PY_VER)"
  exit 1
fi
echo "✓ Python $PY_VER"

# ── .env check ────────────────────────────────────────────────────────────────
if [ ! -f ".env" ]; then
  if [ -f ".env.template" ]; then
    echo "✗ .env not found — copying from .env.template"
    cp .env.template .env
    echo "  → Edit .env and add your GEMINI_API_KEY, then re-run."
    exit 1
  else
    echo "✗ .env not found and no .env.template available"
    exit 1
  fi
fi
if ! grep -q "GEMINI_API_KEY=." .env; then
  echo "✗ GEMINI_API_KEY is empty in .env"
  exit 1
fi
echo "✓ .env OK"

# ── Data directories ──────────────────────────────────────────────────────────
mkdir -p data/cache data/logs
echo "✓ Data directories ready"

# ── Package check ─────────────────────────────────────────────────────────────
echo "  Checking packages..."
$PYTHON -c "import fastapi, uvicorn, yfinance, pandas, numpy, requests, feedparser, dotenv" 2>/dev/null \
  && echo "✓ Core packages installed" \
  || { echo "  Installing missing packages..."; pip install -r requirements.txt -q; }

# ── OpenAlgo check (optional) ─────────────────────────────────────────────────
if curl -s --max-time 2 http://127.0.0.1:5000/api/v1/funds > /dev/null 2>&1; then
  echo "✓ OpenAlgo running on port 5000"
else
  echo "  ⚠ OpenAlgo not detected (order placement will use Upstox direct)"
fi

# ── Market calendar check ─────────────────────────────────────────────────────
DAY=$(date +%u)
if [ "$DAY" -ge 6 ]; then
  echo "  ⚠ Today is a weekend — market closed"
fi

# ── Paper mode reminder ───────────────────────────────────────────────────────
if [ -n "$PAPER_FLAG" ]; then
  echo ""
  echo "  ┌─────────────────────────────────────────┐"
  echo "  │  PAPER TRADING MODE — no real orders     │"
  echo "  └─────────────────────────────────────────┘"
fi

echo ""
echo "  Starting Nexus Alpha..."
echo "  (Ctrl+C to stop cleanly)"
echo ""

# ── Launch with caffeinate (prevents Mac sleep) ───────────────────────────────
if command -v caffeinate &> /dev/null; then
  caffeinate -i $PYTHON main.py $PAPER_FLAG $EXTRA_FLAGS
else
  $PYTHON main.py $PAPER_FLAG $EXTRA_FLAGS
fi
