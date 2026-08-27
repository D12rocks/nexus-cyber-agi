# NEXUS ALPHA — SHARED CONFIGURATION v10.5
# One Source of Truth for Researcher and Executor
# UPGRADED: 2026-04-28 for ₹1000/day target on ₹10k capital

# ── CAPITAL & ALLOCATION ──────────────────────────────────────────
TOTAL_CAPITAL       = 9500          # Strict ₹9.5k account size constraint
CAPITAL_PER_TRADE   = 9000          # Max concentration for brokerage viability
MAX_OPEN_POSITIONS  = 4             # Increased to 4 for concurrent scaling
MAX_TRADES_PER_DAY  = 50            # v13: Hyper-Profit - 50 trades max per day
MARGIN_MULTIPLIER   = 5.0           # Intraday margin multiplier

# ── CORE THRESHOLDS ───────────────────────────────────────────────
# RAISED from 7.0 → 7.5 to ensure only high-conviction trades go through
MIN_AI_SCORE        = 7.5           # Only top-quality signals (prev: 7.0)
MIN_AI_SCORE_BEAR   = 8.5           # Chaos market floor (VIX >= 20)
MIN_RR              = 1.5           # Minimum Risk-to-Reward
MIN_VOLUME_SURGE    = 1.8           # Volume conviction bar
SCALP_TARGET_PCT    = 2.2           # Target 2.2% for ₹1k on 45k leverage
SCALP_SL_PCT        = 1.0           # Stop loss 1.0% (₹450 on 45k capital)
MIN_LIQUIDITY_CR    = 500
MIN_MARKET_CAP_UNIVERSE_CR = 2000
TOP_CANDIDATES      = 21
NEXT_BEST_POOL      = 10
MIN_COMPOSITE_SCORE = 0.55          # Raised for v11
MIN_RELATIVE_STRENGTH = 0.0         # Must be outperforming NIFTY
GEMINI_BATCH_SIZE   = 5
GEMINI_BATCH_DELAY  = 8
GEMINI_RETRY_DELAY  = 65
GEMINI_MAX_RETRIES  = 3

# ── RISK MANAGEMENT ───────────────────────────────────────────────
GLOBAL_MAX_LOSS_RS  = 1000          # v12: Zero-Loss Protocol Kill Switch
PER_STOCK_MAX_LOSS  = TOTAL_CAPITAL * 0.01  # Max 1% account risk per trade
DEFAULT_MIN_SL_PCT  = 0.4           # Minimum SL distance
MAX_ACCOUNT_DRAWDOWN = -3.0         # 3% total account drawdown kill switch

# ── EXIT PARAMETERS ───────────────────────────────────────────────
# v12: Zero-Loss Protocol locking.
TRAIL_TRIGGER_PCT   = 1.0           # Trail only after a solid 1.0% gain
TRAIL_SL_PCT        = 0.4           # Extremely wide trail once locked
MIN_EXIT_PROFIT_PCT = 0.40          # Profit floor to arm smart exits
VOL_DEATH_THRESHOLD = 0.10          # Exit if volume < 10% of peak-bar

# ── COST REALISM ──────────────────────────────────────────────────
EST_SLIPPAGE_PCT    = 0.10          # 0.1% expected slippage per side
BROKERAGE_FLAT      = 20.0          # ₹20 per executed order (Upstox)
STT_SELL_RATE       = 0.00025       # 0.025% on sell side only (intraday)
EXCHANGE_TXN_RATE   = 0.0000345     # 0.00345% each side (NSE)
GST_RATE            = 0.18          # 18% on (brokerage + exchange charges)
STAMP_DUTY_BUY_RATE = 0.00003       # 0.003% on buy side only
SEBI_FEE_RATE       = 0.000001      # 0.0001% each side

# ── FRICTION GATES (tighten when bleeding) ────────────────────────
# If day P&L drops below ₹-50, we immediately tighten everything
GLOBAL_PNL_FRICTION_FLOOR = -50     # Tighten gates early (prev: -10)
AI_SCORE_FRICTION_PENALTY = 1.5     # +1.5 AI score required when in drawdown (prev: 1.0)
RR_FRICTION_PENALTY       = 0.5     # +0.5 RR required when in drawdown

# ── SYSTEM ────────────────────────────────────────────────────────
POLL_INTERVAL       = 5             # v11: Fast 5s polling to catch breakouts early
REPORT_FILE         = "nutana_alpha_report.json"
STATE_FILE          = "nexus_state.json"
TRADE_HISTORY_FILE  = "nexus_trade_history.json"
JOURNAL_FILE        = "nexus_trade_journal.json"
SIGNAL_TTL_SECS     = 1200          # Signals expire after 20 min (prev: 30 min)
EOD_EXIT_HOUR       = 15            # 3 PM
EOD_EXIT_MIN        = 10            # 3:10 PM

# ── NO NEW ENTRIES AFTER 2:30 PM ──────────────────────────────────
NO_NEW_ENTRY_HOUR   = 14            # Hour cutoff
NO_NEW_ENTRY_MIN    = 30            # Min cutoff: no new BUYs after 2:30 PM

# ── STRATEGY WEIGHTS ──────────────────────────────────────────────
DEFAULT_W = {
    "W_VOLUME": 0.16, "W_MOMENTUM": 0.16, "W_TREND": 0.14,
    "W_MEAN_REVERSION": 0.10, "W_FUNDAMENTALS": 0.10, "W_NEWS_CHATTER": 0.04,
    "W_FIBONACCI": 0.06, "W_STOCHASTIC": 0.05, "W_MONEY_FLOW": 0.05,
    "W_CONSENSUS": 0.05, "W_VOLUME_INTELLIGENCE": 0.04,
    "W_VELOCITY": 0.03, "W_VOLATILITY_REGIME": 0.02,
}
ACCESS_TOKEN_FILE   = "access_token.txt"
PRICE_CHECK_SECS    = 15
REPORT_STALE_WARN_MINS = 35
MICRO_QTY_CAP       = 10000

# AGI INJECTED VARIABLE
LOSS_PROTECTION_RED_CANDLES = 2
