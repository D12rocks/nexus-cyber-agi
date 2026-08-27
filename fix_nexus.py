import re

# ── FIX 1: VIX bug (was blocking ALL buys at VIX 25-28) ──────────────────
researcher = "/Users/dhruvarora/upstox_algo/nexus_alpha/research/nexus_super_researcher.py"
with open(researcher, "r") as f:
    code = f.read()

# The bug: VIX 25-28 was returning SELL_ONLY instead of CAUTIOUS_BUY
code = code.replace(
    'return "SELL_ONLY"  # VIX_CAUTIOUS_BUY=28, VIX_SELL_THRESHOLD=30',
    'return "CAUTIOUS_BUY"  # VIX 25-28 → cautious but allows BUY'
)

# ── FIX 2: NaN price protection (after-hours data has NaN last bar) ──────
code = code.replace(
    "latest_close = float(hist['Close'].iloc[-1])",
    "latest_close = float(hist['Close'].dropna().iloc[-1])"
)
code = code.replace(
    "prev_close   = float(hist['Close'].iloc[-2])",
    "prev_close = float(hist['Close'].dropna().iloc[-2])"
)

# ── FIX 3: Skip NaN stocks entirely ──────────────────────────────────────
code = code.replace(
    "if len(hist) < 20:\n            return None\n\n        latest_close",
    "if len(hist) < 20:\n            return None\n\n        # Skip if price data is NaN\n        import math\n        _raw_close = hist['Close'].dropna()\n        if len(_raw_close) < 10 or math.isnan(float(_raw_close.iloc[-1])):\n            return None\n\n        latest_close"
)

with open(researcher, "w") as f:
    f.write(code)
print("✅ nexus_super_researcher.py fixed")

# ── FIX 4: openai_engine.py — Tier 0 ADX fix + lower thresholds ─────────
engine = "/Users/dhruvarora/upstox_algo/nexus_alpha/research/openai_engine.py"
with open(engine, "r") as f:
    eng = f.read()

# Fix: ADX=0 means data issue, not weak trend — don't filter on ADX=0
eng = eng.replace(
    'adx < 15',
    'adx < 15 and adx > 0'
)

# Fix: Lower the RSI filter threshold (was too aggressive)
eng = eng.replace(
    'rsi > 80',
    'rsi > 85'
)

# Fix: Lower volume threshold in Tier 0 (was filtering too many stocks)
eng = eng.replace(
    'vol_surge < 1.0',
    'vol_surge < 0.8'
)

with open(engine, "w") as f:
    f.write(eng)
print("✅ openai_engine.py fixed")

print("\n🎯 All fixes applied. Run the researcher now.")
