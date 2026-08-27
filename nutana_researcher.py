import yfinance as yf
import feedparser
import urllib.parse
import json
import os
import pandas as pd
import io
import requests
import concurrent.futures
import time
import math
import subprocess
from datetime import datetime
from google import genai
from google.genai import types
from dotenv import load_dotenv

# --- CONFIGURATION & AUTH ---
load_dotenv()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
if not GEMINI_API_KEY:
    print("❌ GEMINI_API_KEY not found in .env file. Please add it.")
    exit()

client = genai.Client(api_key=GEMINI_API_KEY)
REPORT_FILE = "nutana_alpha_report.json"

# Manual thematic watchlist injection (User's specific interest sectors)
THEMATIC_WATCHLIST = [
    "ONGC.NS", "HAL.NS", "BEL.NS", "MAZDOCK.NS", 
    "BDL.NS", "BEML.NS", "COCHINSHIP.NS", "SWIGGY.NS", "JWL.NS", "IRCON.NS"
]

# --- AGENTIC NOTIFICATION SYSTEM ---
def send_notification(title, message):
    """Sends native notification to Mac (and iPhone if synced)."""
    try:
        script = f'display notification "{message}" with title "{title}"'
        subprocess.run(["osascript", "-e", script], check=False)
        print(f"🔔 Notification Sent: {title}")
    except Exception as e:
        print(f"⚠️ Notification failed: {e}")

# --- QUANTITATIVE INDICATOR MATH ---
def calculate_rsi(data, periods=14):
    """Calculates the 14-day Relative Strength Index (RSI)."""
    close_delta = data['Close'].diff()
    up = close_delta.clip(lower=0)
    down = -1 * close_delta.clip(upper=0)
    ma_up = up.ewm(com=periods - 1, adjust=True, min_periods=periods).mean()
    ma_down = down.ewm(com=periods - 1, adjust=True, min_periods=periods).mean()
    rsi = ma_up / ma_down
    rsi = 100 - (100 / (1 + rsi))
    return rsi.iloc[-1] if not rsi.empty and not pd.isna(rsi.iloc[-1]) else 50

# --- CORE FUNCTIONS ---
def fetch_live_nifty_500():
    """Downloads ALL 500 stocks directly from NSE by spoofing a real browser session."""
    print("🌐 Establishing secure session with NSE India to fetch Nifty 500...")
    
    headers = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.5",
        "Connection": "keep-alive",
        "Upgrade-Insecure-Requests": "1"
    }
    session = requests.Session()
    session.headers.update(headers)
    
    nifty_url = "https://www.niftyindices.com/IndexConstituent/ind_nifty500list.csv"
    nse_url = "https://archives.nseindia.com/content/indices/ind_nifty500list.csv"
    
    # Attempt 1: NiftyIndices (Primary)
    for attempt in range(3):
        try:
            session.get("https://www.niftyindices.com", timeout=10)
            time.sleep(1) # Let cookies settle
            response = session.get(nifty_url, timeout=10)
            
            if response.status_code == 200 and "Company Name" in response.text and "Symbol" in response.text:
                df = pd.read_csv(io.StringIO(response.text))
                tickers = [f"{symbol}.NS" for symbol in df['Symbol']]
                print(f"✅ Successfully downloaded ALL {len(tickers)} Nifty 500 stocks directly from NSE.")
                return list(set(tickers + THEMATIC_WATCHLIST))
                
        except Exception as e:
            print(f"   ⚠️ NiftyIndices hiccup. Retrying... ({attempt+1}/3)")
            time.sleep(2)

    print("❌ NiftyIndices blocked. Trying NSE Archives fallback...")
    
    # Attempt 2: NSE Archives (Fallback)
    for attempt in range(3):
        try:
            session.get("https://www.nseindia.com", timeout=10)
            time.sleep(1)
            response = session.get(nse_url, timeout=10)
            
            if response.status_code == 200 and "Symbol" in response.text:
                df = pd.read_csv(io.StringIO(response.text))
                tickers = [f"{symbol}.NS" for symbol in df['Symbol']]
                print(f"✅ Successfully downloaded ALL {len(tickers)} Nifty 500 stocks from NSE Archives.")
                return list(set(tickers + THEMATIC_WATCHLIST))
        except Exception as e:
            time.sleep(2)
            
    print("❌ CRITICAL ERROR: Both NSE and NiftyIndices servers rejected the connection.")
    print("🛡️ Deploying Hardcoded Fallback Watchlist to keep the desk operational.")
    return THEMATIC_WATCHLIST

def scan_quant_indicators(ticker, bypass_volume=False):
    """Fetches data, calculates RSI, SMA, Volume Surge, Market Cap, and Fundamentals."""
    try:
        stock = yf.Ticker(ticker)
        hist = stock.history(period="1mo")
        
        if len(hist) < 20: 
            return None
            
        latest_close = float(hist['Close'].iloc[-1])
        prev_close = float(hist['Close'].iloc[-2])
        
        # Volume Buildup Logic (Last 48 hours vs previous month)
        vol_last_2_days = float(hist['Volume'].iloc[-2:].mean())
        vol_prev_month = float(hist['Volume'].iloc[:-2].mean()) if len(hist) > 2 else 1
        vol_surge_ratio = vol_last_2_days / (vol_prev_month + 1)
        
        pct_change = ((latest_close - prev_close) / prev_close) * 100
        rsi_14 = calculate_rsi(hist)
        sma_20 = float(hist['Close'].rolling(window=20).mean().iloc[-1])
        
        try:
            info = stock.info
            company_name = info.get('shortName', ticker.replace('.NS', ''))
            market_cap = info.get('marketCap', float('inf'))
            
            # Institutional & Fundamental Data
            analyst_target = info.get('targetMeanPrice', 'N/A')
            analyst_rec = info.get('recommendationKey', 'none').upper()
            if analyst_rec == 'NONE': analyst_rec = 'N/A'
            
            inst_own = info.get('heldPercentInstitutions', 0)
            promoter_own = info.get('heldPercentInsiders', 0)
            
            trailing_pe = info.get('trailingPE', 'N/A')
            forward_pe = info.get('forwardPE', 'N/A')
            price_to_book = info.get('priceToBook', 'N/A')
            roe = info.get('returnOnEquity', 'N/A')
            profit_margins = info.get('profitMargins', 'N/A')
            debt_to_equity = info.get('debtToEquity', 'N/A')
            fifty_two_wk_high = info.get('fiftyTwoWeekHigh', 'N/A')
            fifty_two_wk_low = info.get('fiftyTwoWeekLow', 'N/A')
            
        except:
            company_name = ticker.replace('.NS', '')
            analyst_target = 'N/A'
            analyst_rec = 'N/A'
            market_cap = float('inf')
            inst_own = 0
            promoter_own = 0
            trailing_pe = forward_pe = price_to_book = roe = profit_margins = debt_to_equity = fifty_two_wk_high = fifty_two_wk_low = 'N/A'
            
        return {
            "symbol": ticker.replace(".NS", ""),
            "name": company_name,
            "price": latest_close,
            "pct_change": pct_change,
            "rsi": rsi_14,
            "sma_20": sma_20,
            "vol_surge_ratio": vol_surge_ratio,
            "market_cap": market_cap,
            "analyst_target": analyst_target,
            "analyst_rec": analyst_rec.replace("_", " "),
            "inst_own": inst_own,
            "promoter_own": promoter_own,
            "trailing_pe": trailing_pe,
            "forward_pe": forward_pe,
            "price_to_book": price_to_book,
            "roe": roe,
            "profit_margins": profit_margins,
            "debt_to_equity": debt_to_equity,
            "fifty_two_wk_high": fifty_two_wk_high,
            "fifty_two_wk_low": fifty_two_wk_low
        }
    except Exception:
        return None

def build_market_matrix(tickers):
    """Processes stocks to find candidates based on criteria."""
    print("⚡ Crunching Market Data, Volume Surges, and Ownership... (This takes ~15 seconds)")
    valid_stocks = []
    
    with concurrent.futures.ThreadPoolExecutor(max_workers=30) as executor:
        results = executor.map(lambda t: scan_quant_indicators(t, bypass_volume=False), tickers)
        for res in results:
            if res: valid_stocks.append(res)
                
    # Filter 1: Market Cap below 50,000 crores (500,000,000,000 INR)
    cap_filtered = [s for s in valid_stocks if s['market_cap'] < 500_000_000_000]
    
    # Filter 2: Significant volume buildup (Sort by volume surge ratio)
    # We want top 21 stocks matching the criteria
    top_candidates = sorted(cap_filtered, key=lambda x: x['vol_surge_ratio'], reverse=True)[:21]
    
    print(f"📊 Market Matrix Built: Feeding top {len(top_candidates)} targets to Gemini.")
    return top_candidates

def fetch_premium_news(stock_data):
    """Stealth Scraper: ET, Moneycontrol, CNBC."""
    news_items = []
    sym = stock_data['symbol']
    name = stock_data.get('name', sym)
    clean_name = name.split("Limited")[0].split("Ltd")[0].strip()
    
    headers = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"}
    query = f'"{clean_name}" OR "{sym}" (site:moneycontrol.com OR site:economictimes.indiatimes.com OR site:cnbctv18.com OR site:livemint.com)'
    encoded_query = urllib.parse.quote(query)
    url = f"https://news.google.com/rss/search?q={encoded_query}+when:3d&hl=en-IN&gl=IN&ceid=IN:en"
    
    try:
        response = requests.get(url, headers=headers, timeout=10)
        feed = feedparser.parse(response.content)
        for entry in feed.entries[:5]:
            news_items.append(f"- [{entry.source.title}] {entry.title}")
    except: pass
        
    return "\n".join(news_items)

def fetch_social_chatter(stock_data):
    """Scrapes Reddit/Twitter proxies for retail chatter."""
    chatter_items = []
    sym = stock_data['symbol']
    name = stock_data.get('name', sym)
    clean_name = name.split("Limited")[0].split("Ltd")[0].strip()
    
    headers = {"User-Agent": "Mozilla/5.0"}
    query = f'"{clean_name}" OR "{sym}" (site:reddit.com OR site:twitter.com OR site:x.com)'
    encoded_query = urllib.parse.quote(query)
    url = f"https://news.google.com/rss/search?q={encoded_query}+when:3d&hl=en-IN&gl=IN&ceid=IN:en"
    
    try:
        response = requests.get(url, headers=headers, timeout=10)
        feed = feedparser.parse(response.content)
        for entry in feed.entries[:5]:
            chatter_items.append(f"- [{entry.source.title}] {entry.title}")
    except: pass
        
    return "\n".join(chatter_items)

def fetch_broker_research(stock_data):
    """Specific scraper for Brokerage Reports from Moneycontrol and Motilal Oswal."""
    research_items = []
    sym = stock_data['symbol']
    name = stock_data.get('name', sym)
    clean_name = name.split("Limited")[0].split("Ltd")[0].strip()
    
    headers = {"User-Agent": "Mozilla/5.0"}
    # Target Moneycontrol Broker Research and Motilal Oswal specifically
    query = f'"{clean_name}" OR "{sym}" ("target" OR "buy" OR "motilal oswal" OR "research 360") (site:moneycontrol.com OR site:motilaloswal.com)'
    encoded_query = urllib.parse.quote(query)
    url = f"https://news.google.com/rss/search?q={encoded_query}+when:14d&hl=en-IN&gl=IN&ceid=IN:en"
    
    try:
        response = requests.get(url, headers=headers, timeout=10)
        feed = feedparser.parse(response.content)
        for entry in feed.entries[:3]:
            research_items.append(f"- [{entry.source.title}] {entry.title}")
    except: pass
        
    return "\n".join(research_items)

def analyze_with_gemini(stock_data, news_text, chatter_text, broker_research_text):
    """Passes Quant Data, Consensus, News, and Chatter to Gemini."""
    
    # Safe format variables
    inst_own_val = stock_data['inst_own']
    inst_own_pct = float(inst_own_val) * 100 if inst_own_val else 0.0
        
    promoter_own_val = stock_data['promoter_own']
    promoter_own_pct = float(promoter_own_val) * 100 if promoter_own_val else 0.0
    
    prompt = f"""
    You are an elite quantitative and fundamental analyst identifying breakout stocks.
    The user wants exactly this criteria evaluated:
    1) Expected target price.
    2) Sudden surge in non-news retail chatter on X, Reddit and other platforms.
    3) Significant volume buildup in the last 48 hours compared to previous months.
    4) Recent stake increases by mutual funds, institutional investors, or promoters.
    5) Insights from broker research (Moneycontrol, Motilal Oswal, etc.).
    6) A detailed fundamental overview using PE, PB, ROE, margins, and debt ratios.
    
    --- DATA ---
    Stock: {stock_data['symbol']} ({stock_data['name']})
    Current Price: ₹{stock_data['price']:.2f}
    Volume BuildUp (Last 48h vs Prev Month): {stock_data['vol_surge_ratio']:.2f}x average
    Market Cap: ₹{stock_data['market_cap'] / 10000000:.2f} Crores
    Institutional Ownership: {inst_own_pct:.2f}%
    Promoter Ownership: {promoter_own_pct:.2f}%
    Broker Consensus: {stock_data['analyst_rec']}
    Analyst Target Price: {stock_data['analyst_target']}
    
    --- FUNDAMENTAL DATA ---
    Trailing PE: {stock_data.get('trailing_pe', 'N/A')}
    Forward PE: {stock_data.get('forward_pe', 'N/A')}
    Price to Book: {stock_data.get('price_to_book', 'N/A')}
    Return on Equity (ROE): {stock_data.get('roe', 'N/A')}
    Profit Margins: {stock_data.get('profit_margins', 'N/A')}
    Debt to Equity: {stock_data.get('debt_to_equity', 'N/A')}
    52-Week High/Low: ₹{stock_data.get('fifty_two_wk_high', 'N/A')} / ₹{stock_data.get('fifty_two_wk_low', 'N/A')}
    
    --- RECENT NEWS ---
    {news_text if news_text else "No major news catalysts today."}
    
    --- SOCIAL CHATTER (Reddit, X, etc) ---
    {chatter_text if chatter_text else "No major chatter detected."}
    
    --- BROKER RESEARCH (Motilal Oswal / Moneycontrol) ---
    {broker_research_text if broker_research_text else "No specific recent broker reports scraped."}
    
    TASK: Provide an expected target price, an AI conviction score (0.0 to 1.0), and a summary of how this stock fits the criteria. State if the sentiment is BULLISH, BEARISH, or NEUTRAL. Provide a detailed thesis overview everything into a comprehensive thesis summarizing the fundamental attributes (PE, PB, ROE), the broker research insights, chatter, and volume buildup.
    
    PROFIT BOOKING LOGIC (Crucial):
    1. Determine a strict 'Intraday Target' (Price where momentum will likely stall).
    2. Determine 'Stop Loss Price' (Price where trend is broken).
    3. Describe 'Momentum Status' (Rising, Peaked, or Falling).
    
    Return ONLY valid JSON:
    {{
        "symbol": "{stock_data['symbol']}",
        "action": "BUY" or "SKIP",
        "sentiment": "BULLISH" or "BEARISH" or "NEUTRAL",
        "confidence_score": 0.0 to 1.0,
        "eod_prediction": "Expected target price in INR",
        "intraday_target": "Specific price to book profit today",
        "stop_loss_price": "Specific price to cut loss",
        "momentum_status": "Rising or Peaked or Falling",
        "analysis": "Provide a detailed thesis overview detailing fundamental metrics, broker research insights, volume buildup, and major stake increases for this stock."
    }}
    """
    
    max_retries = 3
    for attempt in range(max_retries):
        try:
            response = client.models.generate_content(
                model='gemini-2.5-flash',
                contents=prompt,
                config=types.GenerateContentConfig(response_mime_type="application/json"),
            )
            
            raw_text = response.text.strip()
            if raw_text.startswith("```json"): raw_text = raw_text[7:-3].strip()
            elif raw_text.startswith("```"): raw_text = raw_text[3:-3].strip()
                
            return json.loads(raw_text)
            
        except Exception as e:
            error_str = str(e)
            if "429" in error_str or "RESOURCE_EXHAUSTED" in error_str:
                print(f"   ⏳ 429 Limit Hit. Flushing. Sleeping 65 seconds... (Retry {attempt+1}/{max_retries})")
                time.sleep(65) 
            else:
                print(f"   ⚠️ API/JSON Error: {error_str}")
                return None
                
    return None

# --- EXECUTION ---
if __name__ == "__main__":
    print("🟢 NEXUS ALPHA RESEARCH DESK ONLINE (Volume/Chatter Sniper)")
    
    nifty_500_tickers = fetch_live_nifty_500()
    if not nifty_500_tickers:
        print("❌ Could not generate universe. Exiting.")
        exit()
        
    top_candidates = build_market_matrix(nifty_500_tickers)
    master_report = []
    
    for i, stock in enumerate(top_candidates):
        direction = "UP" if stock['pct_change'] > 0 else "DOWN"
        tgt_str = f"₹{stock['analyst_target']}" if stock['analyst_target'] != 'N/A' else 'N/A'
        
        print(f"\n[{i+1}/{len(top_candidates)}] 🧠 Analyzing {stock['symbol']} (₹{stock['price']:.2f}) | Vol Surge: {stock['vol_surge_ratio']:.2f}x | Consensus: {stock['analyst_rec']}")
        
        news = fetch_premium_news(stock)
        chatter = fetch_social_chatter(stock)
        broker_reports = fetch_broker_research(stock)
        
        if news or chatter or broker_reports:
            print(f"   📰 News/Chatter/Broker Reports Acquired.")
        else:
            print(f"   📰 No news/chatter/broker reports found.")
            
        analysis = analyze_with_gemini(stock, news, chatter, broker_reports)
        
        if analysis:
            action = analysis.get("action", "SKIP")
            
            sentiment = analysis.get("sentiment", "NEUTRAL")
            if sentiment == "BULLISH": sent_str = f"🟢 {sentiment}"
            elif sentiment == "BEARISH": sent_str = f"🔴 {sentiment}"
            else: sent_str = f"⚪ {sentiment}"
                
            print(f"   ➤ Sentiment: {sent_str} | Target: {analysis.get('eod_prediction')}")
            print(f"   ➤ AI Score: {analysis.get('confidence_score')}")
            print(f"   ➤ Thesis: {analysis.get('analysis')}")
            
            if action == "BUY":
                # Attach quant data for executor scoring
                analysis['vol_surge'] = stock['vol_surge_ratio']
                analysis['current_price'] = stock['price']
                master_report.append(analysis)
                print(f"   🔥 ACTION: BUY APPROVED")
            else:
                print(f"   🧊 ACTION: SKIPPED (Does not meet entry criteria)")
        else:
            print(f"   🧊 ACTION: SKIPPED (AI failed to return valid analysis)")
                
        # Standard pacing
        time.sleep(5) 
            
    with open(REPORT_FILE, "w") as f:
        json.dump(master_report, f, indent=4)
        
    print(f"\n🎯 Deep Research complete. Found {len(master_report)} execution targets.")
    print(f"Data saved to {REPORT_FILE}. You can now run your executor.")
    
    # --- MISSION CONTROL SUMMARY ---
    if len(master_report) > 0:
        print("\n" + "="*60)
        print(f"📊 MISSION CONTROL: TOP {len(master_report)} EXECUTION CANDIDATES")
        print("="*60)
        print(f"{'#':<3} | {'Symbol':<10} | {'Score':<6} | {'VolSurge':<8} | {'Target':<10} | {'Summary'}")
        print("-" * 80)
        
        for idx, item in enumerate(master_report):
            sym = item.get('symbol', 'N/A')
            score = item.get('confidence_score', 0)
            vol = item.get('vol_surge', 0)
            tgt = item.get('eod_prediction', 'N/A')
            # Brief summary logic
            summary = "Strong momentum."
            if "debt" in item.get('analysis', '').lower() or "high debt" in item.get('analysis', '').lower():
                summary = "Strong tech, watch debt."
            if "volume" in item.get('analysis', '').lower():
                summary = "Volume breakout confirmed."
            
            print(f"{idx+1:<3} | {sym:<10} | {score:<6.2f} | {vol:<8.2f}x | ₹{tgt:<10} | {summary}")
        
        print("="*60)
        top_pick = master_report[0]['symbol']
        send_notification(f"NEXUS ALPHA: {len(master_report)} Targets Found", f"Top Pick: {top_pick}")
    else:
        send_notification("NEXUS ALPHA: No Targets", "AI did not approve any stocks today.")