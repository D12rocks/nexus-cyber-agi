import requests
from config import TOKEN_FILE

BASE_URL = "https://api.upstox.com/v2"

# The CORRECTED Instrument Keys
MISSING_TRADES = {
    "NSE_EQ|INE081A01020": {"symbol": "TATASTEEL", "qty": 1},
    "NSE_EQ|INE528G01035": {"symbol": "YESBANK", "qty": 5}
}

with open(TOKEN_FILE, "r") as f:
    ACCESS_TOKEN = f.read().strip()

headers = {
    "Authorization": f"Bearer {ACCESS_TOKEN}",
    "accept": "application/json",
    "Content-Type": "application/json"
}

print("⚡ Injecting missing trades into the live portfolio...\n")

for token, info in MISSING_TRADES.items():
    payload = {
        "quantity": info["qty"],
        "product": "D",
        "validity": "DAY",
        "price": 0,
        "instrument_token": token,
        "order_type": "MARKET",
        "transaction_type": "BUY",
        "disclosed_quantity": 0,
        "trigger_price": 0,
        "is_amo": False
    }
    
    res = requests.post(f"{BASE_URL}/order/place", headers=headers, json=payload).json()
    
    if res.get("status") == "error":
        err_msg = res.get('errors', [{}])[0].get('message', str(res))
        print(f"❌ FAILED {info['symbol']}: {err_msg}")
    else:
        order_id = res.get('data', {}).get('order_id', 'UNKNOWN')
        print(f"✅ SUCCESS {info['symbol']} | ID: {order_id}")