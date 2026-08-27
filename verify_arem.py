import requests
import json

URL = "http://127.0.0.1:5000/api/v1/placeorder"
API_KEY = "55c1a8ae-7dff-4cbb-8c42-3e2305f5f5fd"

payload = {
    "apikey": API_KEY,
    "strategy": "VERIFICATION_TEST",
    "exchange": "NSE",
    "symbol": "ARE&M",
    "action": "BUY",
    "quantity": 1,
    "pricetype": "MARKET",
    "product": "MIS"
}

print(f"Sending MARKET order for {payload['symbol']} to {URL}...")
try:
    response = requests.post(URL, json=payload, timeout=15)
    print(f"Status Code: {response.status_code}")
    print(f"Response: {json.dumps(response.json(), indent=2)}")
except Exception as e:
    print(f"Error: {e}")
