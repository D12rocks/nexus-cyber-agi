import requests
from config import TOKEN_FILE

BASE_URL = "https://api.upstox.com/v2"


# -----------------------------
# Utility: Load Access Token
# -----------------------------
def get_access_token():
    try:
        with open(TOKEN_FILE, "r") as f:
            return f.read().strip()
    except FileNotFoundError:
        raise Exception("❌ access_token.txt not found. Run auth_server.py first.")


# -----------------------------
# Generic API GET Function
# -----------------------------
def api_get(endpoint):
    access_token = get_access_token()

    headers = {
        "Authorization": f"Bearer {access_token}",
        "accept": "application/json"
    }

    response = requests.get(f"{BASE_URL}{endpoint}", headers=headers)

    if response.status_code == 401:
        raise Exception("❌ Token expired. Run auth_server.py again.")

    if response.status_code != 200:
        raise Exception(f"❌ API Error: {response.status_code} | {response.text}")

    return response.json()


# -----------------------------
# Main Execution
# -----------------------------
if __name__ == "__main__":
    print("\n🔍 Checking API Connection...\n")

    # -------- Profile --------
    profile = api_get("/user/profile")
    profile_data = profile.get("data", {})

    print("✅ USER PROFILE")
    print("-----------------------------")
    print("Name        :", profile_data.get("user_name"))
    print("User ID     :", profile_data.get("user_id"))
    print("Email       :", profile_data.get("email"))
    print("Broker      :", profile_data.get("broker"))
    print("Exchanges   :", profile_data.get("exchanges"))
    print("Products    :", profile_data.get("products"))

    # -------- Funds --------
    funds = api_get("/user/get-funds-and-margin")
    equity = funds.get("data", {}).get("equity", {})
    commodity = funds.get("data", {}).get("commodity", {})

    print("\n💰 EQUITY SEGMENT")
    print("-----------------------------")
    print("Available Margin :", equity.get("available_margin"))
    print("Used Margin      :", equity.get("used_margin"))
    print("Payin Amount     :", equity.get("payin_amount"))
    print("Notional Cash    :", equity.get("notional_cash"))
    print("Exposure Margin  :", equity.get("exposure_margin"))
    print("SPAN Margin      :", equity.get("span_margin"))

    print("\n💰 COMMODITY SEGMENT")
    print("-----------------------------")
    print("Available Margin :", commodity.get("available_margin"))
    print("Used Margin      :", commodity.get("used_margin"))

    print("\n🚀 API Status: WORKING\n")
