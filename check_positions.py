import requests
from config import TOKEN_FILE

BASE_URL = "https://api.upstox.com/v2"

with open(TOKEN_FILE, "r") as f:
    ACCESS_TOKEN = f.read().strip()

headers = {
    "Authorization": f"Bearer {ACCESS_TOKEN}",
    "accept": "application/json"
}

response = requests.get(
    f"{BASE_URL}/portfolio/short-term-positions",
    headers=headers
)

print(response.json())