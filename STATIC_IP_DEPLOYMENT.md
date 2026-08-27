# Static IP Trading Setup

This is the permanent fix for your Upstox/OpenAlgo workflow.

## Why this exists

Upstox now enforces registered static IPs at the **user level** for API order traffic. Their own documentation says:

- static IPs are registered at the **user level**
- they can be changed only **once per calendar week**
- after a successful static-IP update, existing access tokens are invalidated and OAuth must be completed again

Because your laptop moves between home Wi-Fi, college Wi-Fi, and hotspots, local OpenAlgo on your Mac will keep breaking. The clean solution is:

1. run OpenAlgo on a server with a **real public static IP**
2. whitelist that static IP in Upstox
3. point your local researcher / executor / agent to that server

## Recommended architecture

- `researcher`, `executor`, `agent` keep running on your Mac
- `OpenAlgo` runs on a VPS with a static public IP
- your Mac talks to `http://<STATIC_IP>:5000`
- Upstox only ever sees that static IP

## Cheapest practical path

Use a small VPS with a static public IP. A Lightsail or similar VM is the easiest route.

You only need:

- Ubuntu 22.04 or 24.04
- Docker + Docker Compose
- ports `5000` and `8765` open to your IP or temporarily open for setup

## Files in this repo already ready for it

- [nexus_super_executor.py](/Users/dhruvarora/upstox_algo/nexus_super_executor.py)
- [nexus_agent.py](/Users/dhruvarora/upstox_algo/nexus_agent.py)
- [openalgo/docker-compose.yaml](/Users/dhruvarora/upstox_algo/openalgo/docker-compose.yaml)
- [openalgo/start.sh](/Users/dhruvarora/upstox_algo/openalgo/start.sh)
- [openalgo_preflight.sh](/Users/dhruvarora/upstox_algo/openalgo_preflight.sh)

`nexus_super_executor.py` and `nexus_agent.py` now support:

- `OPENALGO_HOST=http://<STATIC_IP>:5000`
- or `OPENALGO_BASE=http://<STATIC_IP>:5000/api/v1`

## VPS setup

### 1. Copy repo or just `openalgo/`

On the server:

```bash
git clone <your-repo-url> upstox_algo
cd upstox_algo/openalgo
```

### 2. Create OpenAlgo `.env`

Use the OpenAlgo env file and set at least:

```env
BROKER_API_KEY='YOUR_UPSTOX_CLIENT_ID'
BROKER_API_SECRET='YOUR_UPSTOX_CLIENT_SECRET'
REDIRECT_URL='http://<STATIC_IP>:5000/upstox/callback'
HOST_SERVER='http://<STATIC_IP>:5000'
FLASK_HOST_IP='0.0.0.0'
FLASK_PORT='5000'
WEBSOCKET_HOST='0.0.0.0'
WEBSOCKET_PORT='8765'
APP_KEY='GENERATE_RANDOM_HEX'
API_KEY_PEPPER='GENERATE_RANDOM_HEX'
```

### 3. Start OpenAlgo

```bash
docker compose up -d --build
```

### 4. Open broker connection

From your browser:

```text
http://<STATIC_IP>:5000
```

Login to OpenAlgo, connect Upstox, generate OpenAlgo API key.

### 5. Whitelist the server static IP in Upstox

In Upstox developer portal, set the static IP to:

```text
<STATIC_IP>
```

After changing static IP:

- complete OAuth again
- reconnect Upstox in OpenAlgo

## Local Mac changes

In [nexus_alpha/.env](/Users/dhruvarora/upstox_algo/nexus_alpha/.env), add:

```env
OPENALGO_HOST=http://<STATIC_IP>:5000
```

Optionally:

```env
OPENALGO_BASE=http://<STATIC_IP>:5000/api/v1
```

Then keep using the same commands locally.

## Morning preflight

Run this before the executor:

```bash
chmod +x /Users/dhruvarora/upstox_algo/openalgo_preflight.sh
/Users/dhruvarora/upstox_algo/openalgo_preflight.sh
```

It checks:

- OpenAlgo reachability
- funds endpoint
- quote endpoint
- your current local public IP

## Normal startup after static-IP migration

### Terminal 1

Only needed if researcher is local:

```bash
cd /Users/dhruvarora/upstox_algo
source .venv/bin/activate
export $(grep -v '^#' nexus_alpha/.env | xargs)
python nexus_alpha/research/nexus_super_researcher.py --loop 5
```

### Terminal 2

```bash
cd /Users/dhruvarora/upstox_algo
source .venv/bin/activate
export $(grep -v '^#' nexus_alpha/.env | xargs)
python nexus_super_executor.py
```

### Terminal 3

```bash
cd /Users/dhruvarora/upstox_algo
source .venv/bin/activate
export $(grep -v '^#' nexus_alpha/.env | xargs)
python nexus_agent.py
```

## Important note

Tailscale `100.x.x.x` addresses are not public internet static IPs for Upstox. They are private mesh IPs and are not the right permanent fix for this broker restriction.
