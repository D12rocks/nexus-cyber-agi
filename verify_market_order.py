import requests
import json
import os
from dotenv import load_dotenv

load_dotenv()

# Configuration
OPENALGO_HOST = os.getenv("OPENALGO_HOST", "http://127.0.0.1:5000")
if not OPENALGO_HOST.startswith("http"):
    OPENALGO_HOST = f"http://{OPENALGO_HOST}"

url = f"{OPENALGO_HOST.rstrip('/')}/api/v1/placeorder"
API_KEY = "55c1a8ae-7dff-4cbb-8c42-3e2305f5f5fd" # Primary API key

payload = {
    "apikey": API_KEY,
    "strategy": "VERIFICATION_TEST",
    "symbol": "SBIN",
    "exchange": "NSE",
    "action": "BUY",
    "pricetype": "MARKET",
    "quantity": 1,
    "product": "CNC",
    "price": 0.0
}

print(f"Sending MARKET order for SBIN to {url}...")
response = requests.post(url, json=payload)
print(f"Status Code: {response.status_code}")
try:
    print(f"Response: {json.dumps(response.json(), indent=2)}")
except Exception as e:
    print(f"Failed to parse JSON response: {e}")
    print(f"Raw response: {response.text}")
