import requests
import time
from config import TOKEN_FILE

# --- SETTINGS ---
BASKET = {
    "NSE_EQ|INE415G01027": {"symbol": "RVNL", "qty": 1},
    "NSE_EQ|INE758T01015": {"symbol": "ZOMATO", "qty": 1},
    "NSE_EQ|INE081A01012": {"symbol": "TATASTEEL", "qty": 1},
    "NSE_EQ|INE062G01034": {"symbol": "YESBANK", "qty": 5},
    "NSE_EQ|INE669E01016": {"symbol": "IDEA", "qty": 10}
}

KILL_SWITCH_LOSS = 150
BASE_URL = "https://api.upstox.com/v2"

# --- AUTH ---
with open(TOKEN_FILE, "r") as f:
    ACCESS_TOKEN = f.read().strip()

headers = {
    "Authorization": f"Bearer {ACCESS_TOKEN}",
    "accept": "application/json",
    "Content-Type": "application/json"
}

# --- FUNCTIONS ---
def place_order(instrument_token, qty, transaction_type):
    payload = {
        "quantity": qty,
        "product": "D", # Delivery
        "validity": "DAY",
        "price": 0,
        "instrument_token": instrument_token,
        "order_type": "MARKET",
        "transaction_type": transaction_type,
        "disclosed_quantity": 0, # REQUIRED FIELD
        "trigger_price": 0,      # REQUIRED FIELD
        "is_amo": False          # REQUIRED FIELD
    }
    try:
        url = f"{BASE_URL}/order/place"
        res = requests.post(url, headers=headers, json=payload).json()
        
        if res.get("status") == "error":
            # Extract the actual error message from Upstox
            err_msg = res.get('errors', [{}])[0].get('message', str(res))
            print(f"❌ FAILED {transaction_type} {qty}x: {err_msg}")
        else:
            order_id = res.get('data', {}).get('order_id', 'UNKNOWN')
            print(f"✅ SUCCESS {transaction_type} {qty}x | ID: {order_id}")
            
    except Exception as e:
        print(f"❌ System Error: {e}")

def get_positions():
    try:
        url = f"{BASE_URL}/portfolio/short-term-positions"
        res = requests.get(url, headers=headers).json()
        return res.get('data', [])
    except Exception as e:
        return []

def smart_kill_switch():
    print("\n🚨 KILL SWITCH ACTIVATED: Closing all positions...")
    positions = get_positions()
    if not positions:
        print("✅ No open positions found.")
        return
    for p in positions:
        qty = int(p['quantity'])
        token = p['instrument_token']
        if qty > 0:
            print(f"🔻 Closing {p['trading_symbol']} (Qty: {qty})...")
            place_order(token, qty, "SELL")
        elif qty < 0:
            print(f"🔺 Closing {p['trading_symbol']} (Qty: {abs(qty)})...")
            place_order(token, abs(qty), "BUY")

# --- EXECUTION LOOP ---
print("🚀 INITIALIZING AGENT COMMANDER...")
print(f"💰 Capital Mode: ₹1000 Cash (Delivery) | Kill Switch: -₹{KILL_SWITCH_LOSS}")

print("\n--- 1. Placing Entry Orders ---")
for key, info in BASKET.items():
    place_order(key, info['qty'], "BUY")

print("\n--- 2. Monitoring PnL (Press Ctrl+C to Stop) ---")
try:
    while True:
        positions = get_positions()
        total_pnl = 0.0
        for p in positions:
            if int(p['quantity']) != 0:
                total_pnl += float(p['unrealised'])

        print(f"📊 Current PnL: ₹{total_pnl:.2f}")

        if total_pnl <= -KILL_SWITCH_LOSS:
            print(f"❌ LOSS LIMIT HIT. TRIGGERING EXIT.")
            smart_kill_switch()
            break
            
        time.sleep(5)
except KeyboardInterrupt:
    print("\n🛑 Manual Stop.")