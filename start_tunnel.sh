#!/bin/bash
# start_tunnel.sh
# Opens SSH tunnel: localhost:5000 → 140.245.9.0:5000
# Run this BEFORE starting nexus_super_executor.py
# Keeps running in background. Kill with: kill $(cat /tmp/nexus_tunnel.pid)

SSH_KEY="$HOME/Downloads/SSH Key Apr 15 2026.key"
SERVER="ubuntu@140.245.9.0"
LOCAL_PORT=5001
REMOTE_PORT=5001
PID_FILE="/tmp/nexus_tunnel.pid"

# Kill old tunnel if running
if [ -f "$PID_FILE" ]; then
    OLD_PID=$(cat "$PID_FILE")
    kill "$OLD_PID" 2>/dev/null
    rm -f "$PID_FILE"
fi

echo "🔗 Starting SSH tunnel: localhost:$LOCAL_PORT → $SERVER:$REMOTE_PORT"

ssh -i "$SSH_KEY" \
    -N \
    -L "${LOCAL_PORT}:127.0.0.1:${REMOTE_PORT}" \
    -o StrictHostKeyChecking=no \
    -o ServerAliveInterval=30 \
    -o ServerAliveCountMax=3 \
    -o ExitOnForwardFailure=yes \
    "$SERVER" \
    &

TUNNEL_PID=$!
echo $TUNNEL_PID > "$PID_FILE"

sleep 2

# Test tunnel
if curl -s --connect-timeout 3 http://127.0.0.1:$LOCAL_PORT > /dev/null 2>&1; then
    echo "✅ Tunnel active (PID $TUNNEL_PID). OpenAlgo reachable at http://127.0.0.1:$LOCAL_PORT"
    echo "   Stop with: kill $TUNNEL_PID"
else
    echo "⚠️  Tunnel started (PID $TUNNEL_PID) but OpenAlgo may not be running on server."
    echo "   SSH to server and run: cd ~/openalgo && docker compose up -d"
fi
