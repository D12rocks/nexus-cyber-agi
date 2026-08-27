#!/bin/bash
# NEXUS PRO — MISSION CONTROL LAUNCHER
# Direct Upstox Integration | Bear Market Weaponized

PROJECT_ROOT="/Users/dhruvarora/upstox_algo"
VENV="$PROJECT_ROOT/.venv"

echo "🚀 INITIALIZING NEXUS PRO..."

# 1. Start Mission Control Backend
echo "📡 Starting Mission Control Backend (Port 8000)..."
export PYTHONPATH=$PYTHONPATH:$PROJECT_ROOT
$VENV/bin/python3 nexus_mission_control/backend/main.py > backend.log 2>&1 &
BACKEND_PID=$!

# 2. Start Mission Control Frontend
echo "🌐 Starting Mission Control Dashboard (Port 5173)..."
cd nexus_mission_control/frontend
export PATH=$PATH:/usr/local/bin
npm run dev > ../../frontend.log 2>&1 &
FRONTEND_PID=$!
cd ../..

# 3. Start Executor
echo "🩸 Launching Nexus Super Executor (BLEED_HARVEST Mode)..."
$VENV/bin/python3 nexus_super_executor.py

# Cleanup on exit
trap "kill $BACKEND_PID $FRONTEND_PID; exit" INT TERM
wait
