#!/usr/bin/env bash
set -euo pipefail

ROOT="/Users/dhruvarora/upstox_algo"
ENV_FILE="$ROOT/nexus_alpha/.env"

if [[ -f "$ENV_FILE" ]]; then
  set -a
  source "$ENV_FILE"
  set +a
fi

OPENALGO_HOST="${OPENALGO_HOST:-http://127.0.0.1:5000}"
OPENALGO_BASE="${OPENALGO_BASE:-${OPENALGO_HOST%/}/api/v1}"

echo "=== NEXUS OpenAlgo Preflight ==="
echo "Host: $OPENALGO_HOST"
echo "Base: $OPENALGO_BASE"
echo

if [[ -z "${OPENALGO_API_KEY:-}" ]]; then
  echo "ERROR: OPENALGO_API_KEY is not set in $ENV_FILE"
  exit 1
fi

echo "1) Ping OpenAlgo"
curl -fsS "${OPENALGO_HOST%/}/auth/check-setup" >/dev/null && echo "   OK: web app reachable"

echo "2) Funds check"
FUNDS_JSON="$(curl -fsS -X POST "${OPENALGO_BASE%/}/funds" \
  -H "Content-Type: application/json" \
  -d "{\"apikey\":\"${OPENALGO_API_KEY}\"}")"
echo "   $FUNDS_JSON"

echo "3) Quote check"
QUOTE_JSON="$(curl -fsS -X POST "${OPENALGO_BASE%/}/quotes" \
  -H "Content-Type: application/json" \
  -d "{\"apikey\":\"${OPENALGO_API_KEY}\",\"symbol\":\"OLAELEC\",\"exchange\":\"NSE\"}")"
echo "   $QUOTE_JSON"

echo "4) Public IP check"
if PUBLIC_IP="$(curl -4 -fsS https://api.ipify.org 2>/dev/null)"; then
  echo "   Current public IP: $PUBLIC_IP"
else
  echo "   Could not resolve public IP from this machine"
fi

echo
echo "Preflight complete."
