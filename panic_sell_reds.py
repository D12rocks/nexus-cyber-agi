import requests
import json
import os
from dotenv import load_dotenv

load_dotenv('/Users/dhruvarora/upstox_algo/nexus_alpha/.env')
OPENALGO_KEY = os.getenv("OPENALGO_API_KEY")
OPENALGO_HOST = os.getenv("OPENALGO_HOST", "http://140.245.9.0:5000").rstrip("/")

def get_positions():
    try:
        r = requests.post(f"{OPENALGO_HOST}/api/v1/positionbook", json={"apikey": OPENALGO_KEY}, timeout=10)
        return r.json().get("data", [])
    except Exception as e:
        print(f"Error fetching positions: {e}")
        return []

def place_order(symbol, qty, side):
    payload = {
        "apikey": OPENALGO_KEY,
        "symbol": symbol,
        "action": side,
        "product": "MIS",
        "quantity": qty,
        "price": 0,
        "pricetype": "MARKET",
        "exchange": "NSE",
        "strategy": "PANIC_SELL",
        "trigger_price": "0",
        "disclosed_quantity": "0",
    }
    r = requests.post(f"{OPENALGO_HOST}/api/v1/placeorder", json=payload, timeout=10)
    print(f"Selling {qty}x {symbol} | Response: {r.text}")

positions = get_positions()
sold_count = 0
for p in positions:
    qty = p.get("quantity", 0)
    pnl = p.get("pnl", 0)
    if qty > 0 and pnl < 0:
        print(f"🔥 Sinking stock detected: {p['symbol']} PNL: {pnl} ... Executing Panic Sell!")
        place_order(p['symbol'], qty, "SELL")
        sold_count += 1

print(f"Done. Sold {sold_count} sinking positions.")
