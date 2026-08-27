#!/bin/bash

# Nexus Cyber AGI Platform - Universal Launcher
# ============================================

echo "🚀 Booting Nexus Cyber AGI Platform..."

# Activate Virtual Environment
source ../.venv/bin/activate
export $(grep -v '^#' ../nexus_alpha/.env | xargs)

# Create data directory if it doesn't exist
mkdir -p data

# Kill any existing processes
pkill -f "python api/nexus_backend.py"
pkill -f "python core/nexus_agi_brain.py"
# Note: not killing npm to avoid killing other projects, but be careful.

echo "⚡ Starting Neural Link Backend (Port 8010)..."
python api/nexus_backend.py > data/backend.log 2>&1 &

echo "🧠 Starting Self-Healing Watchdog Brain..."
python core/nexus_agi_brain.py > data/brain.log 2>&1 &

echo "🌐 Starting Cyberpunk UI..."
cd frontend
npm run dev
