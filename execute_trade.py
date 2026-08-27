import requests
import time
from config import TOKEN_FILE

BASE_URL = "https://api.upstox.com/v2"
INSTRUMENT_KEY = "NSE_EQ|INE00H001014"
QUANTITY = 3

STOPLOSS = 308.55
TARGET = 319.50

with open(TOKEN_FILE, "r") as f:
    ACCESS_TOKEN = f.read().strip()

headers = {
    "Authorization": f"Bearer {ACCESS_TOKEN}",
    "accept": "application/json",
    "Content-Type": "application/json"
}

def get_ltp():
    quote_url = f"{BASE_URL}/market-quote/quotes?instrument_key={INSTRUMENT_KEY}"
    r = requests.get(quote_url, headers=headers).json()
    data = list(r["data"].values())[0]
    return data["last_price"]

def exit_position():
    order_payload = {
        "quantity": QUANTITY,
        "product": "I",
        "validity": "DAY",
        "price": 0,
        "tag": "AUTO_EXIT",
        "instrument_token": INSTRUMENT_KEY,
        "order_type": "MARKET",
        "transaction_type": "SELL",
        "disclosed_quantity": 0,
        "trigger_price": 0,
        "is_amo": False
    }

    order_url = f"{BASE_URL}/order/place"
    response = requests.post(order_url, headers=headers, json=order_payload)
    print("EXIT ORDER:", response.json())

print("Monitoring position...")

while True:
    ltp = get_ltp()
    print("LTP:", ltp)

    if ltp <= STOPLOSS:
        print("STOPLOSS HIT")
        exit_position()
        break

    if ltp >= TARGET:
        print("TARGET HIT")
        exit_position()
        break

    time.sleep(2)