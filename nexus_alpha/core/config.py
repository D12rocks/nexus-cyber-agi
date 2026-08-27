"""
NEXUS ALPHA — core/config.py
Single source of truth for all constants.
Edit this file only; never hardcode values elsewhere.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

# ── API Keys ────────────────────────────────────────────────────────────────
GEMINI_API_KEY      = os.getenv("GEMINI_API_KEY", "")
UPSTOX_API_KEY      = os.getenv("UPSTOX_API_KEY", "")
UPSTOX_API_SECRET   = os.getenv("UPSTOX_API_SECRET", "")
OPENALGO_API_KEY    = os.getenv("OPENALGO_API_KEY", "")
TELEGRAM_TOKEN      = os.getenv("TELEGRAM_TOKEN", "")
TELEGRAM_CHAT_ID    = os.getenv("TELEGRAM_CHAT_ID", "")

# ── Mode ─────────────────────────────────────────────────────────────────────
PAPER_TRADING       = os.getenv("PAPER_TRADING", "false").lower() == "true"
AUTONOMOUS_MODE     = os.getenv("AUTONOMOUS_MODE", "false").lower() == "true"

# ── Market Universe ──────────────────────────────────────────────────────────
UNIVERSE_SIZE       = 500          # NIFTY 500
MAX_CANDIDATES      = 21           # passed from researcher → executor
EXCHANGE            = "NSE"
PRODUCT_TYPE        = "MIS"        # intraday

# ── Capital & Risk ───────────────────────────────────────────────────────────
TOTAL_CAPITAL               = float(os.getenv("TOTAL_CAPITAL", "100000"))
MAX_CAPITAL_PER_STOCK_PCT   = 0.20     # 20% per position
MAX_POSITIONS               = 5
MAX_SECTOR_POSITIONS        = 3
MAX_PORTFOLIO_RISK_PCT      = 0.02     # 2% daily stop-loss on total capital
KILL_SWITCH_LOSS_PCT        = 0.04     # 4% → halt all trading

# ── Signal Thresholds (Tier 0 gate) ─────────────────────────────────────────
MIN_VOLUME_SURGE            = 1.3
MIN_ADX                     = 18
MIN_RSI                     = 35
MAX_RSI                     = 75
MIN_PRICE                   = 50       # ₹ — avoid penny stocks
MAX_PRICE                   = 5000
MIN_MARKET_CAP_CR           = 500      # ₹500 Cr minimum

# ── Gemini Model Tiers ───────────────────────────────────────────────────────
GEMINI_TIER1_MODEL  = "gemini-2.0-flash"
GEMINI_TIER2_MODEL  = "gemini-2.5-flash-preview-05-20"
GEMINI_CACHE_TTL    = 25 * 60          # 25 minutes in seconds
GEMINI_PRICE_DELTA  = 0.012            # 1.2% price move invalidates cache
GEMINI_VOL_DELTA    = 0.5              # 0.5x volume change invalidates cache
GEMINI_MAX_RETRIES  = 3
GEMINI_TIMEOUT      = 30

# ── Exit Strategy ────────────────────────────────────────────────────────────
STOP_LOSS_ATR_MULT          = 1.5
TARGET1_R                   = 1.5      # 1.5 × risk
TARGET2_R                   = 2.5
TARGET3_R                   = 4.0
PARTIAL_EXIT_T1_PCT         = 0.33
PARTIAL_EXIT_T2_PCT         = 0.33
TRAILING_STOP_PCT           = 0.007    # 0.7% trail after T1
EOD_EXIT_TIME               = "15:10"  # hard exit all positions

# ── Execution Timing ─────────────────────────────────────────────────────────
RESEARCH_INTERVAL_MIN       = 5        # researcher cycle in minutes
EXECUTOR_INTERVAL_SEC       = 180      # executor monitor loop
MARKET_OPEN                 = "09:15"
MARKET_CLOSE                = "15:30"
NO_NEW_ENTRIES_AFTER        = "14:30"  # don't open new positions after this

# ── Dashboard / IPC ──────────────────────────────────────────────────────────
PORT_RANGE_START            = 7432
PORT_RANGE_END              = 7451
STATE_FILE                  = BASE_DIR / "data" / "nexus_state.json"
REPORT_FILE                 = BASE_DIR / "data" / "nexus_report.json"
CACHE_DIR                   = BASE_DIR / "data" / "cache"
DB_FILE                     = BASE_DIR / "data" / "nexus.db"
LOG_DIR                     = BASE_DIR / "data" / "logs"

# ── OpenAlgo ─────────────────────────────────────────────────────────────────
OPENALGO_BASE_URL           = "http://127.0.0.1:5000"
OPENALGO_STRATEGY_NAME      = "NexusAlpha"
OPENALGO_TIMEOUT            = 10

# ── Brokerage (Upstox MIS) ───────────────────────────────────────────────────
UPSTOX_BROKERAGE_FLAT       = 20.0     # ₹20 flat per order
UPSTOX_STT_BUY_PCT          = 0.00025  # STT on buy (intraday)
UPSTOX_STT_SELL_PCT         = 0.00025
UPSTOX_SEBI_PCT             = 0.000001
UPSTOX_STAMP_PCT            = 0.00003  # buy side only
UPSTOX_NSE_TRANS_PCT        = 0.0000322
UPSTOX_GST_PCT              = 0.18     # on brokerage + SEBI

# ── Scoring Weights (auto-updated by optimizer) ───────────────────────────────
INDICATOR_WEIGHTS = {
    "bb_squeeze_breakout": 0.20,
    "macd_cross":          0.15,
    "volume_surge":        0.15,
    "supertrend":          0.10,
    "rsi_zone":            0.10,
    "adx_strength":        0.08,
    "obv_trend":           0.07,
    "ema_alignment":       0.07,
    "sector_momentum":     0.05,
    "fundamental":         0.03,
}
