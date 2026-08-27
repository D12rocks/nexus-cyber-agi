import customtkinter as ctk
import threading
import time
import json
import requests
import os
import math
import yfinance as yf
import feedparser
import urllib.parse
import pandas as pd
import io
import concurrent.futures
from datetime import datetime
from google import genai
from google.genai import types
from dotenv import load_dotenv
from config import TOKEN_FILE

# --- CONFIGURATION & ENV ---
load_dotenv()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
AVAILABLE_CAPITAL = 994.48
MAX_LOSS_LIMIT = 150.00
REPORT_FILE = "nutana_alpha_report.json"
BASE_URL = "https://api.upstox.com/v2"

# API Clients
try:
    client = genai.Client(api_key=GEMINI_API_KEY)
except Exception:
    client = None

try:
    with open(TOKEN_FILE, "r") as f:
        ACCESS_TOKEN = f.read().strip()
    headers = {"Authorization": f"Bearer {ACCESS_TOKEN}", "accept": "application/json", "Content-Type": "application/json"}
except Exception:
    headers = {}

# --- GUI THEME SETUP ---
ctk.set_appearance_mode("dark")  
ctk.set_default_color_theme("blue")  

# --- CORE LOGIC FUNCTIONS ---
def fetch_live_nifty_500(log_callback):
    log_callback("🌐 Downloading LIVE Nifty 500 constituents from NSE...")
    url = "https://archives.nseindia.com/content/indices/ind_nifty500list.csv"
    req_headers = {"User-Agent": "Mozilla/5.0"}
    try:
        response = requests.get(url, headers=req_headers, timeout=15)
        if response.status_code == 200:
            df = pd.read_csv(io.StringIO(response.text))
            tickers = [f"{symbol}.NS" for symbol in df['Symbol']]
            log_callback(f"✅ Successfully loaded {len(tickers)} Nifty 500 stocks.")
            return tickers
    except Exception as e:
        log_callback(f"❌ Network error reaching NSE: {e}")
    return []

def fetch_single_stock(ticker):
    try:
        stock = yf.Ticker(ticker)
        hist = stock.history(period="5d")
        if hist.empty: return None
        latest_close = float(hist['Close'].iloc[-1])
        avg_vol = float(hist['Volume'].mean())
        if avg_vol < 1000000: return None 
        return {"symbol": ticker.replace(".NS", ""), "price": latest_close, "avg_volume": avg_vol}
    except Exception:
        return None

def fetch_news(company_name):
    query = urllib.parse.quote(f"{company_name} stock India financial results")
    url = f"https://news.google.com/rss/search?q={query}&hl=en-IN&gl=IN&ceid=IN:en"
    feed = feedparser.parse(url)
    return "\n".join([f"- Source: {e.source.title} | Headline: {e.title}" for e in feed.entries[:4]])


class NexusAlphaApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("NEXUS ALPHA // QUANTITATIVE DESK")
        self.geometry("1280x800")
        self.resizable(False, False)
        
        # Grid Layout (3 columns for a futuristic dashboard feel)
        self.grid_columnconfigure(1, weight=3)
        self.grid_columnconfigure(2, weight=2)
        self.grid_rowconfigure(0, weight=1)

        # === LEFT SIDEBAR (Controls) ===
        self.sidebar = ctk.CTkFrame(self, width=220, corner_radius=0, fg_color="#121212")
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        
        self.logo = ctk.CTkLabel(self.sidebar, text="NEXUS", font=ctk.CTkFont(size=28, weight="bold", family="Courier"), text_color="#00FFAA")
        self.logo.grid(row=0, column=0, padx=20, pady=(30, 0))
        self.sub_logo = ctk.CTkLabel(self.sidebar, text="ALPHA v3.0", font=ctk.CTkFont(size=10, family="Courier"), text_color="#555555")
        self.sub_logo.grid(row=1, column=0, padx=20, pady=(0, 40))

        self.btn_research = ctk.CTkButton(self.sidebar, text="[ INITIATE SCAN ]", font=ctk.CTkFont(weight="bold"), fg_color="#1A1A1A", border_color="#00FFAA", border_width=1, hover_color="#004422", command=self.start_research_thread)
        self.btn_research.grid(row=2, column=0, padx=20, pady=15, ipady=5)

        self.btn_execute = ctk.CTkButton(self.sidebar, text="[ LOAD ALPHA ]", font=ctk.CTkFont(weight="bold"), fg_color="#1A1A1A", border_color="#0088FF", border_width=1, hover_color="#002244", command=self.load_execution_panel)
        self.btn_execute.grid(row=3, column=0, padx=20, pady=15, ipady=5)
        
        self.btn_panic = ctk.CTkButton(self.sidebar, text="🚨 MANUAL OVERRIDE", font=ctk.CTkFont(weight="bold"), fg_color="#880000", hover_color="#FF0000", command=self.panic_sell_thread)
        self.btn_panic.grid(row=5, column=0, padx=20, pady=(150, 10), ipady=5)

        # === MIDDLE PANEL (Execution Cards) ===
        self.middle_panel = ctk.CTkFrame(self, fg_color="#1A1A1A", corner_radius=0)
        self.middle_panel.grid(row=0, column=1, sticky="nsew", padx=2, pady=0)
        
        self.header_frame = ctk.CTkFrame(self.middle_panel, fg_color="#222222", corner_radius=0)
        self.header_frame.pack(fill="x", ipady=10)
        
        self.capital_label = ctk.CTkLabel(self.header_frame, text=f"LIQUIDITY: ₹{AVAILABLE_CAPITAL:.2f}", font=ctk.CTkFont(size=18, weight="bold", family="Courier"), text_color="#00FFAA")
        self.capital_label.pack(side="left", padx=20)
        
        self.action_panel = ctk.CTkScrollableFrame(self.middle_panel, fg_color="transparent")
        self.action_panel.pack(fill="both", expand=True, padx=10, pady=10)
        
        # FIX: The text_color parameter is now correctly outside the CTkFont initialization
        ctk.CTkLabel(self.action_panel, text="AWAITING SYSTEM SCAN...", font=ctk.CTkFont(family="Courier"), text_color="#555555").pack(pady=50)

        # === RIGHT PANEL (Live Matrix Terminal) ===
        self.right_panel = ctk.CTkFrame(self, fg_color="#0A0A0A", corner_radius=0)
        self.right_panel.grid(row=0, column=2, sticky="nsew")
        
        self.terminal_label = ctk.CTkLabel(self.right_panel, text="TERMINAL OUTPUT", font=ctk.CTkFont(size=12, weight="bold", family="Courier"), text_color="#555555")
        self.terminal_label.pack(anchor="w", padx=10, pady=10)
        
        self.console = ctk.CTkTextbox(self.right_panel, font=ctk.CTkFont(family="Courier", size=12), text_color="#00FF00", fg_color="transparent", wrap="word")
        self.console.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self.log_to_console("NEXUS KERNEL INITIALIZED.")
        self.log_to_console("DUAL-THREAT KILL SWITCH: ACTIVE.")

        # Start Background Kill Switch
        threading.Thread(target=self.kill_switch_monitor, daemon=True).start()

    # --- UI HELPERS ---
    def log_to_console(self, text):
        """Thread-safe terminal logging."""
        self.after(0, self._insert_log, text)
        
    def _insert_log(self, text):
        self.console.insert("end", text + "\n")
        self.console.see("end")

    def update_capital(self, new_val):
        global AVAILABLE_CAPITAL
        AVAILABLE_CAPITAL = new_val
        self.capital_label.configure(text=f"LIQUIDITY: ₹{AVAILABLE_CAPITAL:.2f}")

    # --- CORE RESEARCH LOGIC (Nifty 500) ---
    def start_research_thread(self):
        self.btn_research.configure(state="disabled")
        self.console.delete("1.0", "end")
        threading.Thread(target=self.run_deep_research, daemon=True).start()

    def run_deep_research(self):
        self.log_to_console("Initiating deep semantic scan...")
        if not client:
            self.log_to_console("❌ FATAL: Gemini API Key missing.")
            self.after(0, lambda: self.btn_research.configure(state="normal"))
            return
            
        tickers = fetch_live_nifty_500(self.log_to_console)
        if not tickers:
            self.after(0, lambda: self.btn_research.configure(state="normal"))
            return
            
        self.log_to_console("⚡ Spooling 20 parallel worker threads...")
        valid_stocks = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=20) as executor:
            results = executor.map(fetch_single_stock, tickers)
            for res in results:
                if res: valid_stocks.append(res)
                
        valid_stocks = sorted(valid_stocks, key=lambda x: x['avg_volume'], reverse=True)[:10]
        self.log_to_console(f"✅ Filtered to Top {len(valid_stocks)} high-momentum candidates.")
        
        master_report = []
        for stock in valid_stocks:
            sym = stock['symbol']
            self.log_to_console(f"\n🧠 Gemini cross-referencing {sym}...")
            news = fetch_news(sym)
            if not news: 
                self.log_to_console("   ➤ Skipped (No catalysts found)")
                continue
                
            prompt = f"Analyze intraday sentiment for {sym} at ₹{stock['price']}. News:\n{news}\nReturn ONLY JSON: {{'symbol':'{sym}', 'action':'BUY' or 'SKIP', 'confidence_score':0.0-1.0, 'eod_prediction':'target price', 'reasoning':'2 sentence analysis'}}"
            try:
                res = client.models.generate_content(model='gemini-2.5-flash', contents=prompt, config=types.GenerateContentConfig(response_mime_type="application/json"))
                data = json.loads(res.text)
                if data.get('action') == 'BUY':
                    master_report.append(data)
                    self.log_to_console(f"   🔥 ALPHA FOUND: Score {data.get('confidence_score')}")
                else:
                    self.log_to_console("   🧊 Skipped by AI parameters.")
            except Exception as e:
                self.log_to_console(f"⚠️ NLP Error: {e}")
                
        with open(REPORT_FILE, "w") as f:
            json.dump(master_report, f, indent=4)
            
        self.log_to_console(f"\n🎯 CYCLE COMPLETE. Found {len(master_report)} execution targets.")
        self.after(0, lambda: self.btn_research.configure(state="normal"))

    # --- EXECUTION DASHBOARD ---
    def load_execution_panel(self):
        for widget in self.action_panel.winfo_children():
            widget.destroy()
            
        try:
            with open(REPORT_FILE, "r") as f:
                research_data = json.load(f)
        except FileNotFoundError:
            ctk.CTkLabel(self.action_panel, text="NO ALPHA REPORT FOUND", text_color="red").pack(pady=20)
            return

        buy_setups = [s for s in research_data if s.get("action") == "BUY"]
        if not buy_setups:
            ctk.CTkLabel(self.action_panel, text="ZERO TARGETS APPROVED BY AI.", text_color="gray").pack(pady=20)
            return
            
        allocation = AVAILABLE_CAPITAL / len(buy_setups)
        
        for setup in buy_setups:
            self.create_trade_card(setup, allocation)

    def create_trade_card(self, setup, allocation):
        """Builds a sleek data card for each stock."""
        sym = setup['symbol']
        card = ctk.CTkFrame(self.action_panel, fg_color="#222222", corner_radius=10, border_width=1, border_color="#333333")
        card.pack(fill="x", padx=5, pady=8)
        
        header = ctk.CTkFrame(card, fg_color="transparent")
        header.pack(fill="x", padx=15, pady=(15, 5))
        
        ctk.CTkLabel(header, text=sym, font=ctk.CTkFont(size=20, weight="bold", family="Courier"), text_color="#FFFFFF").pack(side="left")
        ctk.CTkLabel(header, text=f"TARGET: {setup.get('eod_prediction')}", font=ctk.CTkFont(size=14, weight="bold"), text_color="#00FFAA").pack(side="right")
        
        ctk.CTkLabel(card, text=setup.get('reasoning', ''), font=ctk.CTkFont(size=12), text_color="#AAAAAA", wraplength=450, justify="left").pack(anchor="w", padx=15, pady=5)
        
        footer = ctk.CTkFrame(card, fg_color="transparent")
        footer.pack(fill="x", padx=15, pady=(5, 15))
        
        ctk.CTkLabel(footer, text=f"AI CONFIDENCE: {setup.get('confidence_score')}", font=ctk.CTkFont(size=11, family="Courier"), text_color="#888888").pack(side="left")
        
        btn = ctk.CTkButton(footer, text="AUTHORIZE TRADE", fg_color="#006633", hover_color="#00AA44", font=ctk.CTkFont(weight="bold"), 
                            command=lambda s=sym, a=allocation, b=btn: threading.Thread(target=self.execute_trade, args=(s, a, b)).start())
        btn.pack(side="right")

    def execute_trade(self, symbol, allocation, btn_widget):
        self.after(0, lambda: btn_widget.configure(text="ROUTING...", state="disabled", fg_color="#555555"))
        clean_symbol = symbol.replace(".NS", "")
        token = f"NSE_EQ|{clean_symbol}"
        
        try:
            url = f"{BASE_URL}/market-quote/quotes?instrument_key={token}"
            res = requests.get(url, headers=headers).json()
            data = list(res.get("data", {}).values())
            
            if not data:
                self.log_to_console(f"❌ Execution failed: Could not map {symbol} to ISIN.")
                self.after(0, lambda: btn_widget.configure(text="FAILED", fg_color="#880000"))
                return
                
            ltp = data[0]["last_price"]
            isin = data[0]["instrument_token"]
            
            max_qty = math.floor(allocation / ltp)
            if max_qty == 0 and ltp <= AVAILABLE_CAPITAL: max_qty = 1
            if max_qty < 1: 
                self.log_to_console(f"⚠️ Insufficient funds for {symbol}.")
                self.after(0, lambda: btn_widget.configure(text="NO FUNDS", fg_color="#880000"))
                return
            
            payload = {"quantity": max_qty, "product": "I", "validity": "DAY", "price": 0, "instrument_token": isin, "order_type": "MARKET", "transaction_type": "BUY", "disclosed_quantity": 0, "trigger_price": 0, "is_amo": False, "tag": "GUI_EXEC"}
            
            exec_res = requests.post(f"{BASE_URL}/order/place", headers=headers, json=payload).json()
            if exec_res.get("status") == "success":
                new_cap = AVAILABLE_CAPITAL - (max_qty * ltp)
                self.update_capital(new_cap)
                self.log_to_console(f"✅ EXECUTED: {max_qty}x {symbol} at ₹{ltp}")
                self.after(0, lambda: btn_widget.configure(text="DEPLOYED", fg_color="#003311"))
            else:
                self.log_to_console(f"❌ Broker Rejected {symbol}: {exec_res}")
                self.after(0, lambda: btn_widget.configure(text="REJECTED", fg_color="#880000"))
                
        except Exception as e:
            self.log_to_console(f"❌ API Error: {e}")

    # --- SECURITY MODULE ---
    def kill_switch_monitor(self):
        while True:
            now = datetime.now()
            try:
                res = requests.get(f"{BASE_URL}/portfolio/short-term-positions", headers=headers).json()
                positions = res.get('data', [])
                
                total_pnl = sum(float(p['unrealised']) for p in positions if int(p['quantity']) != 0)
                
                if total_pnl <= -MAX_LOSS_LIMIT:
                    self.log_to_console(f"🚨 MAX LOSS BREACHED (₹{total_pnl}). LIQUIDATING.")
                    self.trigger_liquidation(positions)
                elif now.hour == 15 and now.minute >= 14:
                    self.log_to_console("🚨 15:14 IST. INITIATING EOD LIQUIDATION.")
                    self.trigger_liquidation(positions)
                    
            except Exception:
                pass
            time.sleep(10)

    def trigger_liquidation(self, positions=None):
        if positions is None:
            try:
                positions = requests.get(f"{BASE_URL}/portfolio/short-term-positions", headers=headers).json().get('data', [])
            except: positions = []
            
        count = 0
        for p in positions:
            qty = int(p['quantity'])
            if qty > 0:
                requests.post(f"{BASE_URL}/order/place", headers=headers, json={"quantity": qty, "product": "I", "validity": "DAY", "price": 0, "instrument_token": p['instrument_token'], "order_type": "MARKET", "transaction_type": "SELL", "disclosed_quantity": 0, "trigger_price": 0, "is_amo": False})
                count += 1
                
        self.log_to_console(f"🏁 DESK FLAT. SQUARED OFF {count} POSITIONS.")
        
    def panic_sell_thread(self):
        self.log_to_console("🚨 MANUAL OVERRIDE INITIATED.")
        threading.Thread(target=self.trigger_liquidation, daemon=True).start()

if __name__ == "__main__":
    app = NexusAlphaApp()
    app.mainloop()