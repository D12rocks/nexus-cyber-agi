import requests
import json
import math
import time
import threading
import os
import pandas as pd
import numpy as np
import yfinance as yf
import ssl
import textwrap
import re
from datetime import datetime

# --- SYSTEM CONFIGURATION ---
BASE_URL = "https://api.upstox.com/v2"
REPORT_FILE = "nutana_alpha_report.json"
TOKEN_FILE = "access_token.txt"

# RISK PARAMETERS
MAX_LOSS_LIMIT = 150.00          # Global panic sell if total PnL drops below this
PER_STOCK_STOP_LOSS = 20.00      # HARD SAFETY NET: Sell specific stock if unrealized loss hits -20 Rs
TARGET_POSITIONS = 3             # Max number of stocks to hold simultaneously
AUTO_REINVEST = True             # If True, auto-buys next target after stop-loss

# BROKERAGE & TAXES (Upstox Estimation)
TRANSACTION_COST_PCT = 0.0005    # 0.05% approximate statutory drag per trade
UPSTOX_INSTRUMENTS = {}          # In-memory dictionary for symbol-to-ISIN mapping

# Smart State Trackers
USE_MANUAL_CAPITAL = False
MANUAL_CAPITAL_BALANCE = 0.0

# --- AUTHENTICATION ---
try:
    with open(TOKEN_FILE, "r") as f:
        ACCESS_TOKEN = f.read().strip()
except FileNotFoundError:
    print("❌ Token file not found. Run auth_server.py first.")
    exit()

headers = {
    "Authorization": f"Bearer {ACCESS_TOKEN}",
    "accept": "application/json",
    "Content-Type": "application/json"
}

# --- LIVE CAPITAL FETCH (SMART OVERRIDE) ---
def get_live_capital():
    """Fetches exact margin from Upstox. Falls back to manual tracking if API fails."""
    global USE_MANUAL_CAPITAL, MANUAL_CAPITAL_BALANCE
    
    if USE_MANUAL_CAPITAL:
        return MANUAL_CAPITAL_BALANCE
        
    try:
        url = f"{BASE_URL}/user/get-funds-and-margin"
        params = {"segment": "SEC"} # SEC = Equities
        res = requests.get(url, headers=headers, params=params).json()
        
        if res.get("status") == "success":
            return float(res['data']['equity']['available_margin'])
        else:
            err_msg = res.get('errors', [{}])[0].get('message', str(res))
            print(f"\n⚠️ Upstox Ledger Sync Failed: {err_msg}")
            
    except Exception as e:
        print(f"\n❌ API Error fetching capital: {e}")
        
    # MANUAL OVERRIDE
    print("🛡️ Switching to Internal Manual Capital Tracking Mode.")
    USE_MANUAL_CAPITAL = True
    while True:
        try:
            manual_cap = input("👉 Enter your available trading capital manually (e.g. 500.50): ₹")
            MANUAL_CAPITAL_BALANCE = float(manual_cap)
            return MANUAL_CAPITAL_BALANCE
        except ValueError:
            print("❌ Invalid input. Please enter numbers only.")

# --- HELPER: CLEAN PRICE STRING ---
def clean_price(price_str):
    """Removes currency symbols and text to return a clean float."""
    if isinstance(price_str, (int, float)):
        return float(price_str)
    if not isinstance(price_str, str):
        return 0.0
    # Remove commas, currency symbols, and non-numeric characters except dot.
    cleaned = re.sub(r"[^\d.]", "", str(price_str))
    try:
        return float(cleaned)
    except:
        return 0.0

# --- QUANTITATIVE EXECUTION MATH (HMA & VOLATILITY) ---
def get_wma(prices, period):
    weights = np.arange(1, period + 1)
    return prices.rolling(window=period).apply(lambda x: np.dot(x, weights) / weights.sum(), raw=True)

def get_hma(prices, period=14):
    half_length = int(period / 2)
    sqrt_length = int(np.sqrt(period))
    wma_half = get_wma(prices, half_length)
    wma_full = get_wma(prices, period)
    raw_hma = (wma_half * 2) - wma_full
    return get_wma(raw_hma, sqrt_length)

def calculate_execution_metrics(symbol, ai_score):
    try:
        stock = yf.Ticker(f"{symbol}.NS")
        hist = stock.history(period="1mo")
        if len(hist) < 20: return None
        
        close = hist['Close']
        current_price = close.iloc[-1]
        
        tr = hist['High'] - hist['Low']
        atr = tr.rolling(14).mean().iloc[-1]
        volatility_pct = (atr / current_price) * 100
        
        hma_14 = get_hma(close, 14).iloc[-1]
        exec_score = (ai_score * 50) + (volatility_pct * 5) 
        
        trend = "FLAT"
        if current_price > hma_14:
            exec_score += 20 
            trend = "UP"
        else:
            exec_score -= 15 
            trend = "DOWN"
            
        return {
            "volatility": volatility_pct,
            "hma": hma_14,
            "trend": trend,
            "exec_score": exec_score,
            "cmp": current_price
        }
    except Exception: return None

# --- MASTER INSTRUMENT MAPPER ---
def fetch_instrument_mapping():
    print("🌐 Downloading Upstox Master Instrument Database...")
    try:
        try:
            _create_unverified_https_context = ssl._create_unverified_context
        except AttributeError: pass
        else: ssl._create_default_https_context = _create_unverified_https_context
        
        url = "https://assets.upstox.com/market-quote/instruments/exchange/NSE.csv.gz"
        df = pd.read_csv(url)
        df_eq = df[df['instrument_key'].astype(str).str.startswith('NSE_EQ|')]
        
        global UPSTOX_INSTRUMENTS
        UPSTOX_INSTRUMENTS = dict(zip(df_eq['tradingsymbol'], df_eq['instrument_key']))
        print(f"✅ Successfully mapped {len(UPSTOX_INSTRUMENTS)} NSE Equity Contracts.")
    except Exception as e:
        print(f"❌ Failed to download instrument list: {e}")
        exit()

def get_market_data(symbol):
    clean_symbol = symbol.replace(".NS", "").strip()
    instrument_key = UPSTOX_INSTRUMENTS.get(clean_symbol)
    if not instrument_key: return None, None
    
    try:
        url = f"{BASE_URL}/market-quote/quotes?instrument_key={instrument_key}"
        res = requests.get(url, headers=headers).json()
        if res.get("status") == "error": return None, None
        data = list(res.get("data", {}).values())
        if data: return data[0]["last_price"], instrument_key
    except Exception: pass
    return None, None

def place_order(instrument_token, qty, side):
    payload = {
        "quantity": qty, "product": "I", "validity": "DAY", "price": 0,
        "instrument_token": instrument_token, "order_type": "MARKET",
        "transaction_type": side, "disclosed_quantity": 0, "trigger_price": 0,
        "is_amo": False, "tag": "NEXUS_AGENTIC"
    }
    try:
        res = requests.post(f"{BASE_URL}/order/place", headers=headers, json=payload).json()
        if res.get("status") == "success":
            print(f"✅ {side} {qty}x Executed Successfully! | ID: {res['data']['order_id']}")
            return True
        else:
            print(f"❌ {side} Failed: {res.get('errors', [{}])[0].get('message')}")
    except Exception as e: print(f"❌ API Error: {e}")
    return False

# --- RISK MANAGEMENT MODULE ---
def trigger_liquidation(positions=None):
    if positions is None:
        try: positions = requests.get(f"{BASE_URL}/portfolio/short-term-positions", headers=headers).json().get('data', [])
        except: positions = []
            
    liquidated_count = 0
    for p in positions:
        qty = int(p['quantity'])
        if qty > 0:
            print(f"🔪 SQUARING OFF LONG: {p['trading_symbol']} (Qty: {qty})")
            place_order(p['instrument_token'], qty, "SELL")
            liquidated_count += 1
            
    if liquidated_count == 0: print("✅ No open positions found. Desk is flat.")
    else: print("🏁 ALL POSITIONS LIQUIDATED.")
    
def get_live_positions():
    """Fetches currently open intraday/short-term positions."""
    try:
        res = requests.get(f"{BASE_URL}/portfolio/short-term-positions", headers=headers).json()
        if res.get("status") == "success":
            return [p for p in res.get('data', []) if int(p['quantity']) > 0]
    except Exception as e:
        print(f"❌ Error fetching positions: {e}")
    return []

# --- SMART LOGIC: VOLUME CHECK ---
def check_volume_exhaustion(symbol):
    """Checks if volume is dying out to signal profit booking."""
    try:
        stock = yf.Ticker(f"{symbol}.NS")
        hist = stock.history(period="1d", interval="1m")
        if len(hist) < 15: return False # Not enough data
        
        current_vol = hist['Volume'].iloc[-5:].mean()
        avg_vol = hist['Volume'].iloc[:-5].mean()
        
        # If volume drops below 20% of average, consider it exhausted
        if current_vol < (avg_vol * 0.2):
            return True
    except: pass
    return False

# --- ANSI COLORS FOR FUTURISTIC UI ---
class c:
    PURPLE = '\033[95m'
    CYAN = '\033[96m'
    DARKCYAN = '\033[36m'
    BLUE = '\033[94m'
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    RED = '\033[91m'
    BOLD = '\033[1m'
    UNDERLINE = '\033[4m'
    END = '\033[0m'

# --- MAIN TERMINAL ---
if __name__ == "__main__":
    print(f"{c.CYAN}{c.BOLD}⚡ NEXUS ALPHA EXECUTION TERMINAL (AGENTIC MAX PROFIT EDITION){c.END}")
    
    fetch_instrument_mapping()
    
    # Check Live Capital on Startup
    startup_capital = get_live_capital()
    if not USE_MANUAL_CAPITAL:
        print(f"🏦 Live Upstox Ledger Sync: ₹{startup_capital:.2f} Available Margin")
    
    try:
        with open(REPORT_FILE, "r") as f:
            research_data = json.load(f)
    except FileNotFoundError:
        print(f"❌ {REPORT_FILE} not found. Run the researcher first.")
        exit()

    # Support both old list format and new dict format (from super_researcher)
    if isinstance(research_data, dict):
        # New format: extract candidates + buy_candidates
        all_candidates = research_data.get("candidates", []) + research_data.get("buy_candidates", [])
        # Deduplicate by symbol
        seen = set()
        candidates_list = []
        for cand in all_candidates:
            sym = cand.get("symbol", "")
            if sym and sym not in seen:
                seen.add(sym)
                candidates_list.append(cand)
    else:
        candidates_list = research_data  # old plain-list format

    buy_setups = [s for s in candidates_list if s.get("action") == "BUY" or s.get("signal_direction") == "BUY"]
    if not buy_setups:
        print("⚠️ No actionable BUY setups approved by AI. Keeping powder dry.")
        exit()
    print(f"\n📋 Pre-Execution Scan: Evaluating {len(buy_setups)} AI setups...")
    
    # --- PRE-SCORING & SORTING ---
    scored_setups = []
    for setup in buy_setups:
        sym = setup['symbol']
        metrics = calculate_execution_metrics(sym, float(setup.get('confidence_score', 0.5)))
        if metrics:
            setup['exec_score'] = metrics['exec_score']
            setup['volatility'] = metrics['volatility']
            setup['hma_trend'] = metrics['trend']
            scored_setups.append(setup)
            
    sorted_targets = sorted(scored_setups, key=lambda x: x['exec_score'], reverse=True)
    pending_targets = sorted_targets.copy()
    
    print("\n🌊 INITIATING CYCLICAL WATERFALL DEPLOYMENT...")
    
    # --- RESTORED: Local State Tracking ---
    active_positions = [] # {symbol, token, qty, entry, target, stop_loss, peak_pnl}
    positions_acquired = 0
    skipped_targets = []
    
    # --- DEPLOYMENT PHASE ---
    while positions_acquired < TARGET_POSITIONS and pending_targets:
        setup = pending_targets.pop(0)
        
        live_capital = get_live_capital()
        if live_capital <= 50:
            print(f"\n💸 Capital depleted (Remaining: ₹{live_capital:.2f}). Halting deployment.")
            break
            
        symbol = setup['symbol']
        ltp, isin_token = get_market_data(symbol)
        
        if not ltp or not isin_token:
            continue
            
        slots_left = TARGET_POSITIONS - positions_acquired
        current_chunk = live_capital / slots_left
        max_qty = math.floor(current_chunk / ltp)
        
        if max_qty == 0 and ltp <= live_capital:
            max_qty = math.floor(live_capital / ltp)
            
        if max_qty < 1:
            print(f"\n{c.YELLOW}⚠️ Skipping {symbol}: Price ₹{ltp:.2f} exceeds available capital ₹{live_capital:.2f}.{c.END}")
            skipped_targets.append(setup)
            continue
            
        trade_cost = max_qty * ltp
        
        sentiment_icon = f"{c.GREEN}🟢 BULLISH{c.END}" if setup.get('sentiment') == "BULLISH" else f"{c.RED}🔴 BEARISH{c.END}" if setup.get('sentiment') == "BEARISH" else f"{c.YELLOW}⚪ NEUTRAL{c.END}"
        
        print(f"\n{c.PURPLE}══════════════════════════════════════════════════════════════════════{c.END}")
        print(f"{c.BOLD}📈 STOCK: {symbol} | Target: {setup.get('eod_prediction')}{c.END}")
        print(f"🧠 Sentiment: {sentiment_icon} | AI Score: {setup.get('confidence_score')}")
        print(f"🔬 HMA Trend: {setup['hma_trend']} | Volatility: {setup['volatility']:.2f}% | Final Score: {setup['exec_score']:.1f}")
        
        thesis = setup.get('analysis', 'No thesis provided.')
        wrapped_thesis = textwrap.fill(thesis, width=68, initial_indent="💡 Thesis: ", subsequent_indent="   ")
        print(f"{c.CYAN}{wrapped_thesis}{c.END}")
        
        print(f"{c.PURPLE}══════════════════════════════════════════════════════════════════════{c.END}")
        print(f"💵 Live Price: ₹{ltp:.2f}")
        print(f"📦 Suggested Qty: {max_qty} shares (Cost: ₹{trade_cost:.2f})")
        print(f"💰 Available Capital: ₹{live_capital:.2f}")
        
        # --- FIX: ASK FOR BUY DECISION FIRST ---
        decision = input(f"👉 Execute BUY order for {max_qty}x {symbol}? [y/n]: ").strip().lower()
        
        if decision == 'y':
            # --- NEW FEATURE: CUSTOM EXIT ASK (MOVED HERE) ---
            print(f"{c.YELLOW}⚙️ Manual Override Settings:{c.END}")
            ans = input(f"   Set custom Target/StopLoss for {symbol}? [y/n]: ").lower()
            
            # Default values using safe cleaner
            target_price = clean_price(setup.get('intraday_target', ltp*1.02)) if setup.get('intraday_target') else ltp*1.02
            stop_loss = clean_price(setup.get('stop_loss_price', ltp*0.98)) if setup.get('stop_loss_price') else ltp*0.98
            
            if ans == 'y':
                try:
                    t_input = input(f"   Enter Target Price (Default {target_price:.2f}): ")
                    sl_input = input(f"   Enter Stop Loss Price (Default {stop_loss:.2f}): ")
                    if t_input: target_price = clean_price(t_input)
                    if sl_input: stop_loss = clean_price(sl_input)
                except: pass
                
            print(f"🎯 Settings Confirmed -> Target: ₹{target_price:.2f} | StopLoss: ₹{stop_loss:.2f}")
            
            if place_order(isin_token, max_qty, "BUY"):
                positions_acquired += 1
                active_positions.append({
                    'symbol': symbol, 'token': isin_token, 'qty': max_qty, 
                    'entry': ltp, 'target': target_price, 'stop_loss': stop_loss, 
                    'peak_pnl': 0.0
                })
                if USE_MANUAL_CAPITAL:
                    MANUAL_CAPITAL_BALANCE -= trade_cost
                    print(f"💼 Internal Ledger Updated: ₹{MANUAL_CAPITAL_BALANCE:.2f}")
                else:
                    time.sleep(1) # Sync pause
                    print(f"💼 Live Upstox Balance Synced: ₹{get_live_capital():.2f}")
        else:
            print(f"⏭️ Trade declined. Skipping.")
            skipped_targets.append(setup)
            
        # --- RESTORED: RE-EVALUATION LOOP ---
        if len(pending_targets) == 0 and positions_acquired < TARGET_POSITIONS and len(skipped_targets) > 0:
            print(f"\n🔄 END OF LIST. Re-evaluating skipped stocks...")
            pending_targets = skipped_targets.copy()
            skipped_targets = [] 
            
    print("\n✅ Deployment phase complete.")
    print(f"🛡️ TRANSITIONING TO AGENTIC LIVE MONITORING.")
    print(f"   📉 Per-Stock Stop Loss: -₹{PER_STOCK_STOP_LOSS}")
    print(f"   💸 Global Max Loss: -₹{MAX_LOSS_LIMIT}")
    
    try:
        while True:
            now = datetime.now()
            
            # --- 1. FETCH LIVE ACTIVE POSITIONS ---
            api_positions = get_live_positions()
            api_syms = {p['trading_symbol'] for p in api_positions}
            local_syms = {p['symbol'] for p in active_positions}
            
            # --- NEW: DETECT MANUAL TRADES ---
            
            # A. Detect Manual Exits
            exited = local_syms - api_syms
            for sym in exited:
                print(f"\n👋 Detected Manual Exit: {sym}. Slot opened.")
                active_positions = [p for p in active_positions if p['symbol'] != sym]
                
                # SUGGEST NEXT BEST
                if pending_targets:
                    next_best = pending_targets.pop(0)
                    ns = next_best['symbol']; nltp, ntoken = get_market_data(ns)
                    if nltp:
                        print(f"\n{c.GREEN}💡 NEXT BEST OPPORTUNITY DETECTED:{c.END}")
                        print(f"   📈 {ns} | Score: {next_best['exec_score']:.1f}")
                        print(f"   💡 {next_best.get('analysis', '')[:80]}...")
                        print(f"   🎯 Target: {next_best.get('intraday_target')}")
                        dec = input(f"   👉 AUTO-BUY {ns}? [y/n]: ").lower()
                        if dec == 'y':
                            nqty = math.floor(get_live_capital() / nltp)
                            if nqty > 0 and place_order(ntoken, nqty, "BUY"):
                                active_positions.append({
                                    'symbol': ns, 'token': ntoken, 'qty': nqty, 'entry': nltp,
                                    'target': clean_price(next_best.get('intraday_target', nltp*1.02)),
                                    'stop_loss': clean_price(next_best.get('stop_loss_price', nltp*0.98)),
                                    'peak_pnl': 0.0
                                })
            
            # B. Detect Manual Entries
            entered = api_syms - local_syms
            for sym in entered:
                print(f"\n{c.YELLOW}⚠️ Detected Manual Buy: {sym}. Syncing...{c.END}")
                p_data = next((p for p in api_positions if p['trading_symbol'] == sym), None)
                if p_data:
                    # Use default logic for targets if not in research list
                    t_price = float(p_data['buy_price']) * 1.02
                    s_loss = float(p_data['buy_price']) * 0.98
                    active_positions.append({
                        'symbol': sym, 'token': p_data['instrument_token'], 
                        'qty': int(p_data['quantity']), 'entry': float(p_data['buy_price']),
                        'target': t_price, 'stop_loss': s_loss, 'peak_pnl': 0.0
                    })
            
            # --- 2. GLOBAL PNL & KILLSWITCHES ---
            global_pnl = sum(float(p['unrealised']) for p in api_positions)
            
            if global_pnl <= -MAX_LOSS_LIMIT:
                print(f"\n{c.RED}🚨 GLOBAL STOP LOSS HIT (PnL ₹{global_pnl:.2f}). LIQUIDATING ALL.{c.END}")
                trigger_liquidation(api_positions)
                os._exit(0)
                
            if now.hour == 15 and now.minute >= 10:
                print(f"\n{c.RED}🚨 TIME IS 15:10 IST. EOD AUTO-LIQUIDATING ALL.{c.END}")
                trigger_liquidation(api_positions)
                os._exit(0)
            
            # --- 3. INDIVIDUAL MONITORING LOOP ---
            for p in active_positions:
                ltp, _ = get_market_data(p['symbol'])
                if not ltp: continue
                
                pnl = (ltp - p['entry']) * p['qty']
                
                # Track Peak PnL
                if pnl > p['peak_pnl']: p['peak_pnl'] = pnl
                
                exit_reason = None
                
                # A. Target Hit
                if ltp >= p['target']: exit_reason = f"🎯 TARGET HIT (₹{ltp})"
                
                # B. Stop Loss
                if ltp <= p['stop_loss']: exit_reason = f"🛑 STOP LOSS (₹{ltp})"
                
                # C. Profit Fade (Dynamic Trailing)
                # If we had a peak profit of 30, and we are now at 10 (lost 20), exit.
                # We want to protect at least 70% of the peak.
                if p['peak_pnl'] > 5.0:
                    safety_threshold = p['peak_pnl'] * 0.7
                    if pnl < safety_threshold:
                        exit_reason = f"📉 MOMENTUM FADE (Peak ₹{p['peak_pnl']:.2f} -> Now ₹{pnl:.2f})"
                
                # D. Volume Exhaustion (Smart Profit Booking)
                if check_volume_exhaustion(p['symbol']) and pnl > 0:
                    exit_reason = f"🚫 VOLUME DIED (Taking profit ₹{pnl:.0f})"
                
                # EXECUTE EXIT
                if exit_reason:
                    print(f"\n{c.RED}{exit_reason} | SELLING {p['symbol']}{c.END}")
                    if place_order(p['token'], p['qty'], "SELL"):
                        active_positions.remove(p)
                else:
                    col = c.GREEN if pnl >= 0 else c.RED
                    print(f"   [MONITOR] {p['symbol']}: ₹{ltp} | PnL: {col}₹{pnl:.2f}{c.END}")
            
            time.sleep(10)
            
    except KeyboardInterrupt:
        print(f"\n{c.YELLOW}🛑 Terminal closed. Real-time active monitoring stopped.{c.END}")