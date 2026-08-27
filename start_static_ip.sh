#!/bin/bash
# start_static_ip.sh
# 1. Copies mini_proxy.py to server
# 2. Starts HTTP CONNECT proxy on server (port 8899)
# 3. SSH tunnels port 8899 to localhost
# Run executor with: HTTPS_PROXY=http://127.0.0.1:8899 python nexus_super_executor.py

SSH_KEY="$HOME/Downloads/SSH Key Apr 15 2026.key"
SERVER="ubuntu@140.245.9.0"
PROXY_PORT=8899
PID_FILE="/tmp/nexus_proxy.pid"

# Kill old tunnel
if [ -f "$PID_FILE" ]; then
    OLD_PID=$(cat "$PID_FILE")
    kill "$OLD_PID" 2>/dev/null
    rm -f "$PID_FILE"
    echo "🔴 Killed old proxy tunnel."
fi

# Kill old proxy on server
ssh -i "$SSH_KEY" -o StrictHostKeyChecking=no "$SERVER" \
    "pkill -f mini_proxy.py 2>/dev/null; echo 'Server proxy cleared.'"

# Copy mini_proxy.py to server
echo "📤 Uploading mini_proxy.py to server..."
scp -i "$SSH_KEY" -o StrictHostKeyChecking=no \
    mini_proxy.py "$SERVER":~/mini_proxy.py

# Start proxy on server in background
echo "🚀 Starting HTTP proxy on server (port $PROXY_PORT)..."
ssh -i "$SSH_KEY" -o StrictHostKeyChecking=no "$SERVER" \
    "nohup python3 ~/mini_proxy.py > /tmp/mini_proxy.log 2>&1 &"

sleep 1

# SSH tunnel: localhost:8899 → server:8899
echo "🔗 Opening SSH tunnel: localhost:$PROXY_PORT → server:$PROXY_PORT..."
nohup ssh -i "$SSH_KEY" \
    -N \
    -L "${PROXY_PORT}:127.0.0.1:${PROXY_PORT}" \
    -o StrictHostKeyChecking=no \
    -o ServerAliveInterval=30 \
    -o ServerAliveCountMax=5 \
    "$SERVER" > /tmp/nexus_tunnel.log 2>&1 &
PROXY_PID=$!

TUNNEL_PID=$!
echo $TUNNEL_PID > "$PID_FILE"
sleep 2

if kill -0 "$TUNNEL_PID" 2>/dev/null; then
    echo ""
    echo "✅ Static IP proxy READY (PID $TUNNEL_PID)"
    echo "   Upstox will see: 140.245.9.0"
    echo ""
    echo "👉 Run executor:"
    echo "   HTTPS_PROXY=http://127.0.0.1:$PROXY_PORT HTTP_PROXY=http://127.0.0.1:$PROXY_PORT python nexus_super_executor.py"
    echo ""
    echo "   Stop with: kill $TUNNEL_PID"
else
    echo "❌ Tunnel failed. Check SSH key or server."
fi
