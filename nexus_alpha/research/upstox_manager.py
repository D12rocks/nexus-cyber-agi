import upstox_client
import os
import json
import time
import threading
import logging
from datetime import datetime, timezone, timedelta
from dotenv import load_dotenv
import pandas as pd

# Setup logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
log = logging.getLogger("Nexus.Upstox")

class UpstoxManager:
    """
    NEXUS AGI — HARDENED UPSTOX SDK MANAGER
    Direct integration via SDK v2. Eliminates OpenAlgo bridge.
    Features:
    - Autonomous Auth Detection
    - Thread-safe WebSocket LTP Cache
    - Multi-modal Paper/Live execution
    - Auto-reconnecting streams
    """
    def __init__(self, access_token=None):
        load_dotenv(override=True)
        load_dotenv("nexus_alpha/.env", override=True)
        
        self.api_key = os.getenv("UPSTOX_API_KEY")
        self.api_secret = os.getenv("UPSTOX_API_SECRET")
        self.access_token = access_token or self._load_token()
        self.paper_mode = os.getenv("PAPER_TRADING", "false").lower() == "true"
        
        # Core State
        self.ltp_cache = {} # symbol -> price
        self.order_cache = {} # order_id -> status_dict
        self.instruments = {} # symbol -> key
        self.streamer = None
        self.portfolio_streamer = None
        self.is_connected = False
        self._lock = threading.Lock()
        
        # Initialize SDK
        self.config = upstox_client.Configuration()
        self.config.access_token = self.access_token

        # ── STATIC IP HTTP PROXY ──────────────────────────────────────
        # urllib3 natively supports http:// CONNECT proxies.
        # Start proxy first: bash start_static_ip.sh
        http_proxy = os.getenv("HTTPS_PROXY") or os.getenv("HTTP_PROXY")
        
        # Auto-detect local static IP proxy if user forgot env vars
        if not http_proxy:
            import socket
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(0.5)
            if sock.connect_ex(('127.0.0.1', 8899)) == 0:
                http_proxy = "http://127.0.0.1:8899"
            sock.close()

        if http_proxy and http_proxy.startswith("http://"):
            self.config.proxy = http_proxy
            log.info(f"🔗 STATIC IP MODE: All API calls via {http_proxy} → 140.245.9.0")

        self.api_instance = upstox_client.ApiClient(self.config)
        
        self.order_api = upstox_client.OrderApi(self.api_instance)
        self.user_api = upstox_client.UserApi(self.api_instance)
        self.market_api = upstox_client.MarketQuoteApi(self.api_instance)
        self.portfolio_api = upstox_client.PortfolioApi(self.api_instance)
        
        # Setup instruments and auth
        self._load_instruments()
        self.ensure_auth()
        
        if not self.paper_mode:
            self.init_streams()

    def _load_token(self):
        token_paths = ["access_token.txt", "nexus_alpha/access_token.txt", "../access_token.txt"]
        for path in token_paths:
            if os.path.exists(path):
                with open(path, "r") as f:
                    return f.read().strip()
        return os.getenv("ACCESS_TOKEN")

    def _load_instruments(self):
        """Loads from local CSV or downloads from Upstox if missing/old."""
        csv_path = os.path.join(os.path.dirname(__file__), "nse_instruments.csv")
        needs_download = not os.path.exists(csv_path)
        
        if not needs_download:
            # Check age — if older than 24h, refresh
            mtime = os.path.getmtime(csv_path)
            if (time.time() - mtime) > 86400:
                needs_download = True

        if needs_download:
            log.info("Downloading fresh instrument master from Upstox...")
            try:
                import requests
                url = "https://assets.upstox.com/market-quote/instruments/exchange/complete.csv.gz"
                r = requests.get(url, stream=True)
                import gzip
                with open(csv_path, 'wb') as f:
                    f.write(gzip.decompress(r.content))
                log.info("Instrument master updated successfully.")
            except Exception as e:
                log.error(f"Failed to download instrument master: {e}")

        try:
            if os.path.exists(csv_path):
                df = pd.read_csv(csv_path)
                # Filter for NSE_EQ and BSE_EQ for speed
                df = df[df['exchange'].isin(['NSE_EQ', 'BSE_EQ'])]
                self.instruments = dict(zip(df['tradingsymbol'], df['instrument_key']))
                log.info(f"Loaded {len(self.instruments)} instruments.")
        except Exception as e:
            log.error(f"Error parsing instruments: {e}")

    def ensure_auth(self):
        """Verifies if the current token is alive. If not, requests action."""
        try:
            res = self.user_api.get_profile("2.0")
            if res.status == "success":
                self.is_connected = True
                log.info(f"Upstox Auth Verified: Welcome {res.data.user_name}")
            else:
                log.error("Upstox Auth Failed: Token might be expired.")
                self.is_connected = False
        except Exception as e:
            log.warning(f"Auth verification error: {e}")
            self.is_connected = False
            # Generate Login URL as fallback
            login_url = f"https://api.upstox.com/v2/login/authorization/dialog?response_type=code&client_id={self.api_key}&redirect_uri=http://127.0.0.1:5000"
            log.info(f"RE-AUTH REQUIRED: Visit this URL to get a new code:\n{login_url}")

    def init_streams(self, symbols=None):
        """Initialize background WebSocket thread for real-time LTP."""
        if self.paper_mode or not self.access_token: 
            return

        keys = []
        if symbols:
            for s in symbols:
                k = self.instruments.get(s)
                if k: keys.append(k)
        
        if not keys:
            log.warning("No instruments provided for streaming. Skipping WebSocket init.")
            return

        def on_message(data):
            """Decoded JSON data from MarketDataStreamerV3."""
            try:
                # Upstox V3 structure: data['feeds'][instrument_key]['ltpc']['ltp']
                feeds = data.get('feeds', {})
                for key, feed in feeds.items():
                    if 'ltpc' in feed and 'ltp' in feed['ltpc']:
                        ltp = float(feed['ltpc']['ltp'])
                        with self._lock:
                            self.ltp_cache[key] = ltp
            except Exception as e:
                log.error(f"Error in WebSocket message parsing: {e}")

        def on_open():
            log.info("🚀 Upstox WebSocket: Connection established.")

        def on_error(error):
            log.error(f"❌ Upstox WebSocket Error: {error}")

        def on_close():
            log.warning("🔌 Upstox WebSocket: Connection closed.")

        try:
            self.streamer = upstox_client.MarketDataStreamerV3(
                api_client=self.api_instance,
                instrumentKeys=keys,
                mode='ltpc'
            )
            
            self.streamer.on("message", on_message)
            self.streamer.on("open", on_open)
            self.streamer.on("error", on_error)
            self.streamer.on("close", on_close)
            
            threading.Thread(target=self.streamer.connect, daemon=True).start()
            log.info(f"Market Data Feed started for {len(keys)} symbols.")
        except Exception as e:
            log.error(f"Failed to start WebSocket: {e}")

    def get_ltp(self, symbol):
        """Returns the latest price. Hits cache first, then REST API, then yfinance."""
        key = self.instruments.get(symbol, symbol)
        
        # 1. Check WebSocket cache
        with self._lock:
            if key in self.ltp_cache:
                cached = self.ltp_cache[key]
                if cached and cached > 0:
                    return cached
        
        # 2. Fallback to REST API
        try:
            api_response = self.market_api.ltp(key, "2.0")
            if api_response.status == "success":
                data = api_response.data
                price = float(data[key].last_price)
                if price > 0:
                    with self._lock:
                        self.ltp_cache[key] = price
                    return price
        except Exception:
            pass

        # 3. Last resort: yfinance (slightly delayed but always works)
        try:
            import yfinance as yf
            for suffix in [".NS", ".BO"]:
                h = yf.Ticker(f"{symbol}{suffix}").history(period="1d", interval="1m")
                if len(h) > 0:
                    price = float(h["Close"].dropna().iloc[-1])
                    if price > 0:
                        log.debug(f"⚡ LTP via yfinance fallback: {symbol} = ₹{price}")
                        return price
        except Exception:
            pass

        return 0.0

    def get_funds(self):
        if self.paper_mode: return 1000000.0
        try:
            api_response = self.user_api.get_user_fund_margin("2.0")
            if api_response.status == "success":
                data = api_response.data
                # FORCE DEBUG DUMP
                try:
                    debug_file = "nexus_alpha/funds_debug.json"
                    with open(debug_file, "w") as f:
                        # Convert SDK object to dict for JSON serialization
                        import json
                        # Many SDK objects have a to_dict() method
                        if hasattr(data, 'to_dict'):
                            json.dump(data.to_dict(), f, indent=2)
                        else:
                            json.dump(str(data), f)
                except: pass
                
                # Upstox SDK can return objects or dicts depending on version
                # Aggressive Parsing: Try every possible way to find the margin
                try:
                    # 1. Check if it's a dict or can be converted to one
                    d = None
                    if isinstance(data, dict):
                        d = data
                    elif hasattr(data, 'to_dict'):
                        d = data.to_dict()
                    else:
                        # Fallback: if it looks like a dict string, eval it
                        import ast
                        s_data = str(data)
                        if s_data.startswith('{'):
                            try: d = ast.literal_eval(s_data)
                            except: pass
                    
                    if d:
                        # Try nested dict access
                        equity = d.get('equity')
                        if equity:
                            if isinstance(equity, dict):
                                val = equity.get('available_margin')
                                if val is not None: return float(val)
                            elif hasattr(equity, 'available_margin'):
                                return float(equity.available_margin)
                    
                    # 2. Try Attribute access (Standard SDK)
                    if hasattr(data, 'equity') and data.equity:
                        eq = data.equity
                        if hasattr(eq, 'available_margin'):
                            return float(eq.available_margin)
                    
                    # 3. NUCLEAR FALLBACK: Raw string search in repr
                    # This handles the case where the SDK returns a "Black Box" object
                    s_repr = repr(data)
                    import re
                    # Look for 'available_margin': 1234.56
                    match = re.search(r"'available_margin':\s*([\d\.]+)", s_repr)
                    if match:
                        return float(match.group(1))
                    
                    # Also look for available_margin=1234.56 (object style)
                    match = re.search(r"available_margin=([\d\.]+)", s_repr)
                    if match:
                        return float(match.group(1))

                except Exception as e:
                    log.error(f"Aggressive Fund parsing failed: {e}")
            return 0.0
        except Exception as e:
            log.error(f"Error fetching funds: {e}")
            return 0.0

    def place_order(self, symbol, qty, transaction_type, order_type="MARKET", product="I", price=0.0):
        if self.paper_mode:
            ltp = self.get_ltp(symbol)
            order_id = f"PAPER-{int(time.time())}"
            log.info(f"[PAPER] {transaction_type} {qty} {symbol} @ ₹{ltp:.2f}")
            return {"success": True, "order_id": order_id, "paper": True}
            
        try:
            instrument_key = self.instruments.get(symbol)
            if not instrument_key: return {"success": False, "error": f"Instrument {symbol} not found"}

            body = upstox_client.PlaceOrderRequest(
                quantity=qty,
                product=product,
                transaction_type=transaction_type,
                order_type=order_type,
                price=price if order_type == "LIMIT" else 0.0,
                instrument_token=instrument_key,
                disclosed_quantity=0,
                trigger_price=0.0,
                is_amo=False,
                validity="DAY"
            )
            
            api_response = self.order_api.place_order(body, "2.0")
            if api_response.status == "success":
                order_id = api_response.data.order_id
                
                # Verify order status to catch instant rejections (margin, etc.)
                import time
                time.sleep(0.5)
                try:
                    # Some Upstox SDK versions take order_id as kwarg or positional
                    # We try to fetch the order book and find our order
                    book = self.order_api.get_order_book("2.0")
                    if book.status == "success":
                        for order in book.data:
                            oid = order.order_id if hasattr(order, 'order_id') else order.get('order_id')
                            if oid == order_id:
                                stat = order.status if hasattr(order, 'status') else order.get('status', '')
                                if str(stat).lower() in ["rejected", "cancelled"]:
                                    msg = getattr(order, 'status_message', 'Rejected by exchange/broker')
                                    if not msg and isinstance(order, dict): msg = order.get('status_message', 'Rejected')
                                    log.error(f"Order {order_id} REJECTED: {msg}")
                                    return {"success": False, "error": f"Rejected: {msg}"}
                                break
                except Exception as e:
                    log.warning(f"Order verification failed: {e}")

                log.info(f"Order Placed: {symbol} {transaction_type} {qty} @ {price} | ID: {order_id}")
                return {"success": True, "order_id": order_id}
            return {"success": False, "error": api_response.status}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def get_positions(self):
        if self.paper_mode: return []
        try:
            api_response = self.portfolio_api.get_positions("2.0")
            if api_response.status == "success":
                return api_response.data
            return []
        except Exception as e:
            log.error(f"Error fetching positions: {e}")
            return []

    def get_status(self):
        """Multi-modal status for AGI dashboard."""
        funds = self.get_funds()
        return {
            "mode": "PAPER" if self.paper_mode else "LIVE",
            "auth": "CONNECTED" if self.is_connected else "RE-AUTH REQ",
            "funds": funds,
            "ltp_cache_size": len(self.ltp_cache),
            "instruments": len(self.instruments)
        }
