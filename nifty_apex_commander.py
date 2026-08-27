import requests
import time
import json
import math
from datetime import datetime
from config import TOKEN_FILE

# --- SYSTEM CONFIGURATION ---
BASE_URL = "https://api.upstox.com/v2"
MAX_CAPITAL = 1000.0          
TRAILING_STOP_PCT = 0.01      
INITIAL_STOP_PCT = 0.015      
RESEARCH_FILE = "agent_research.json" # Fixed filename

# --- TRANSLATION MAP ---
# Maps the English names from your JSON to Upstox API tokens
INSTRUMENT_MAP = {
    "Tata Steel": "NSE_EQ|INE081A01020",
    "Yes Bank": "NSE_EQ|INE528G01035",
    "Vodafone Idea": "NSE_EQ|INE669E01016",
    "RVNL": "NSE_EQ|INE415G01027",
    "Zomato": "NSE_EQ|INE758T01015"
}

# --- STATE MANAGEMENT ---
active_positions = {}         
available_capital = MAX_CAPITAL

with open(TOKEN_FILE, "r") as f:
    ACCESS_TOKEN = f.read().strip()

headers = {
    "Authorization": f"Bearer {ACCESS_TOKEN}",
    "accept": "application/json",
    "Content-Type": "application/json"
}

# --- CORE FUNCTIONS ---
def get_ltp(instrument_token):
    try:
        url = f"{BASE_URL}/market-quote/quotes?instrument_key={instrument_token}"
        res = requests.get(url, headers=headers).json()
        data = list(res.get("data", {}).values())
        if data:
            return data[0]["last_price"]
    except Exception:
        pass
    return None

def place_order(instrument_token, qty, side, tag="AUTO_EXEC"):
    payload = {
        "quantity": qty,
        "product": "I", 
        "validity": "DAY",
        "price": 0,
        "instrument_token": instrument_token,
        "order_type": "MARKET",
        "transaction_type": side,
        "disclosed_quantity": 0,
        "trigger_price": 0,
        "is_amo": False,
        "tag": tag
    }
    try:
        res = requests.post(f"{BASE_URL}/order/place", headers=headers, json=payload).json()
        if res.get("status") == "success":
            print(f"✅ {side} {qty}x {instrument_token} | ID: {res['data']['order_id']}")
            return True
        else:
            print(f"❌ {side} Failed: {res.get('errors', [{}])[0].get('message')}")
    except Exception as e:
        print(f"❌ API Error: {e}")
    return False

def hard_kill_switch():
    print("\n🚨 TIME IS 15:14 IST. INITIATING MASS LIQUIDATION.")
    try:
        res = requests.get(f"{BASE_URL}/portfolio/short-term-positions", headers=headers).json()
        positions = res.get('data', [])
        
        for p in positions:
            qty = int(p['quantity'])
            token = p['instrument_token']
            symbol = p['trading_symbol']
            
            if qty > 0:
                print(f"🔪 SQUARING OFF LONG: {symbol} (Qty: {qty})")
                place_order(token, qty, "SELL", tag="KILL_SWITCH")
            elif qty < 0:
                print(f"🔪 SQUARING OFF SHORT: {symbol} (Qty: {abs(qty)})")
                place_order(token, abs(qty), "BUY", tag="KILL_SWITCH")
                
        print("🏁 ALL POSITIONS LIQUIDATED. DESK SHUTTING DOWN FOR THE DAY.")
        exit(0)
    except Exception as e:
        print(f"❌ Kill Switch Error: {e}")

# --- ANALYTICS ENGINE ---
def load_alpha_queue():
    try:
        with open(RESEARCH_FILE, "r") as f:
            data = json.load(f)
            # Fixed key: using confidence_score instead of conviction_score
            sorted_alpha = sorted(data.items(), key=lambda x: x[1].get('confidence_score', 0), reverse=True)
            return sorted_alpha
    except Exception as e:
        print(f"⚠️ Research file error: {e}")
        return []

def scan_and_reinvest():
    global available_capital
    if available_capital < 100:
        return 
        
    alpha_queue = load_alpha_queue()
    if not alpha_queue:
        return

    for symbol_name, analysis in alpha_queue:
        # Check if the LLM thinks it's BULLISH
        if analysis.get("intent") != "BULLISH":
            continue

        # Map the English name to the Upstox API token
        instrument_key = INSTRUMENT_MAP.get(symbol_name)
        
        if not instrument_key or instrument_key in active_positions:
            continue 
            
        ltp = get_ltp(instrument_key)
        if not ltp: continue
        
        max_qty = math.floor(available_capital / ltp)
        if max_qty > 0:
            print(f"⚡ REINVESTING: Deploying ₹{available_capital:.2f} into {symbol_name} (Score: {analysis['confidence_score']})")
            
            if place_order(instrument_key, max_qty, "BUY", tag="REINVEST"):
                active_positions[instrument_key] = {
                    "symbol": symbol_name,
                    "qty": max_qty,
                    "buy_price": ltp,
                    "peak_price": ltp
                }
                available_capital -= (max_qty * ltp)
                break 

# --- THE MASTER LOOP ---
print("🟢 NIFTY APEX COMMANDER ONLINE")
print(f"💰 Initial Capital: ₹{available_capital}")

scan_and_reinvest()

loop_counter = 0

while True:
    now = datetime.now()
    
    if now.hour == 15 and now.minute >= 14:
        hard_kill_switch()
        
    keys_to_remove = []
    
    for token, pos in active_positions.items():
        ltp = get_ltp(token)
        if not ltp: continue
        
        if ltp > pos["peak_price"]:
            pos["peak_price"] = ltp
            
        trailing_stop_price = pos["peak_price"] * (1 - TRAILING_STOP_PCT)
        hard_stop_price = pos["buy_price"] * (1 - INITIAL_STOP_PCT)
        
        pnl_pct = (ltp - pos["buy_price"]) / pos["buy_price"]
        
        exit_reason = None
        if ltp <= trailing_stop_price and pnl_pct > 0:
            exit_reason = "TRAILING STOP (PROFIT SECURED)"
        elif ltp <= hard_stop_price:
            exit_reason = "HARD STOP LOSS HIT"
            
        if exit_reason:
            print(f"⚠️ {exit_reason} for {pos['symbol']} at {ltp}. Peak was {pos['peak_price']}.")
            if place_order(token, pos["qty"], "SELL", tag="PROFIT_TAKE"):
                available_capital += (pos["qty"] * ltp)
                keys_to_remove.append(token)
                
    for k in keys_to_remove:
        del active_positions[k]
        
    if available_capital > 200: 
        scan_and_reinvest()
        
    # Heartbeat to show it's alive
    loop_counter += 1
    if loop_counter % 5 == 0:
        print(f"⏱️ [Heartbeat] Monitoring {len(active_positions)} positions. Available Capital: ₹{available_capital:.2f}")

    time.sleep(3)