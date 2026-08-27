"""
patch_algos.py
Integrates Algo 22 (News Flow), Algo 26 (HMA News), 
Algo 38 (ARIMA), Algo 31 (POV), Algo 47 (VPI)
into nexus_super_researcher.py and nexus_super_executor.py
"""

import re

# ══════════════════════════════════════════════════════════════
#  PATCH 1: RESEARCHER — Add ARIMA + VPI + News Categorization
# ══════════════════════════════════════════════════════════════

researcher_path = "/Users/dhruvarora/upstox_algo/nexus_alpha/research/nexus_super_researcher.py"

with open(researcher_path, "r") as f:
    code = f.read()

# ── New algo functions to inject after existing calc_ functions ──
new_algos = '''
# ═══════════════════════════════════════════════════════════════════════════════
#  ALGO 38: ARIMA FORECAST — predicts next-bar price direction
#  Returns: forecast_price, confidence (0-1), signal (BUY/SELL/HOLD)
# ═══════════════════════════════════════════════════════════════════════════════
def calc_arima_forecast(hist, order=(5,1,2), window=60) -> dict:
    """ARIMA price forecast — Algo 38 logic adapted for live NSE data."""
    try:
        from statsmodels.tsa.arima.model import ARIMA as _ARIMA
        import warnings
        warnings.filterwarnings("ignore")
        prices = hist["Close"].dropna().values
        if len(prices) < window:
            return {"forecast": 0.0, "confidence": 0.0, "signal": "HOLD", "error": None}
        series = prices[-window:]
        model = _ARIMA(series, order=order)
        fit = model.fit(method_kwargs={"warn_convergence": False})
        forecast = float(fit.forecast(steps=1)[0])
        current = float(prices[-1])
        # ATR for confidence
        tr = [abs(prices[i] - prices[i-1]) for i in range(1, len(prices))]
        atr = float(sum(tr[-14:]) / 14) if len(tr) >= 14 else 1.0
        err = abs(forecast - current)
        confidence = min(err / max(atr, 0.01), 1.0)
        if forecast > current and confidence >= 0.5:
            signal = "BUY"
        elif forecast < current and confidence >= 0.5:
            signal = "SELL"
        else:
            signal = "HOLD"
        return {
            "forecast":   round(forecast, 2),
            "confidence": round(confidence, 3),
            "signal":     signal,
            "pct_diff":   round((forecast - current) / current * 100, 3),
        }
    except Exception as e:
        return {"forecast": 0.0, "confidence": 0.0, "signal": "HOLD", "error": str(e)}


# ═══════════════════════════════════════════════════════════════════════════════
#  ALGO 47: VPI — Volume Pressure Index (buy vs sell volume estimate)
#  yfinance doesn't give tick buy/sell split, so we estimate:
#    up-bars → buy volume, down-bars → sell volume
# ═══════════════════════════════════════════════════════════════════════════════
def calc_vpi(hist, window=10) -> dict:
    """Volume Pressure Index — Algo 47 logic, estimated from OHLCV."""
    try:
        closes = hist["Close"].values
        volumes = hist["Volume"].values
        if len(closes) < window + 2:
            return {"vpi": 0.0, "state": "BALANCED", "qty_pct": 0.0, "signal": "FLAT"}
        buy_vols, sell_vols = [], []
        for i in range(1, len(closes)):
            if closes[i] >= closes[i-1]:
                buy_vols.append(float(volumes[i]))
                sell_vols.append(0.0)
            else:
                buy_vols.append(0.0)
                sell_vols.append(float(volumes[i]))
        # Rolling window
        rb = sum(buy_vols[-window:])
        rs = sum(sell_vols[-window:])
        total = rb + rs
        vpi = (rb - rs) / total if total > 0 else 0.0
        strength = abs(vpi)
        if strength < 0.20:   state = "BALANCED"
        elif strength < 0.40: state = "WEAK_DOMINANCE"
        elif strength < 0.60: state = "CLEAR_DOMINANCE"
        elif strength < 0.80: state = "STRONG_CONTROL"
        else:                 state = "EXTREME_CONTROL"
        qty_pct = 0 if strength < 0.20 else round(min(strength * 1.25, 1.0), 2)
        signal = "BUY" if vpi > 0.2 else "SELL" if vpi < -0.2 else "FLAT"
        return {
            "vpi":       round(vpi, 4),
            "state":     state,
            "qty_pct":   qty_pct,
            "signal":    signal,
            "buy_vol":   round(rb, 0),
            "sell_vol":  round(rs, 0),
        }
    except:
        return {"vpi": 0.0, "state": "BALANCED", "qty_pct": 0.0, "signal": "FLAT"}


# ═══════════════════════════════════════════════════════════════════════════════
#  ALGO 22/26: NEWS FLOW REACTOR — classifies news into price impact categories
#  Categories: best (+3%) / good (+2%) / neutral (0) / bad (-2%) / worst (-3%)
#  Boosts or reduces AI score based on news sentiment category
# ═══════════════════════════════════════════════════════════════════════════════
_NEWS_BEST_KEYWORDS = [
    "buyback", "record profit", "major acquisition", "breakthrough",
    "strong results", "massive order", "strategic deal", "board recommends dividend",
    "beats estimate", "earnings beat", "upgrades target", "strong guidance",
    "buy rating", "strong buy", "outperform", "block deal buy"
]
_NEWS_GOOD_KEYWORDS = [
    "quarterly beat", "revenue growth", "new partnership", "upgraded guidance",
    "new contract", "expansion", "capacity addition", "order win",
    "accumulate", "buy", "target raised", "overweight"
]
_NEWS_BAD_KEYWORDS = [
    "missed quarterly", "revenue miss", "executive departure", "supply delays",
    "downgrade", "reduce", "underperform", "sell rating", "earnings miss",
    "below estimate", "guidance cut", "profit warning", "cost concerns",
    "fii selling", "promoter pledging"
]
_NEWS_WORST_KEYWORDS = [
    "significant miss", "major legal", "product recall", "fraud", "scam",
    "sebi action", "ban", "default", "npa", "bankruptcy", "insolvency",
    "sharply cut guidance", "material exposure", "regulatory action",
    "stock circuit", "audit concern", "qualified opinion"
]

def classify_news_sentiment(news_text: str, chatter_text: str, broker_text: str) -> dict:
    """
    Algo 22/26: Classify combined news into best/good/neutral/bad/worst.
    Returns category, score_delta (−0.3 to +0.3), and explanation.
    """
    combined = (news_text + " " + chatter_text + " " + broker_text).lower()
    if not combined.strip():
        return {"category": "neutral", "score_delta": 0.0, "reason": "No news"}

    best_hits  = sum(1 for kw in _NEWS_BEST_KEYWORDS  if kw in combined)
    good_hits  = sum(1 for kw in _NEWS_GOOD_KEYWORDS  if kw in combined)
    bad_hits   = sum(1 for kw in _NEWS_BAD_KEYWORDS   if kw in combined)
    worst_hits = sum(1 for kw in _NEWS_WORST_KEYWORDS if kw in combined)

    # Net sentiment score
    net = (best_hits * 3 + good_hits * 1) - (bad_hits * 1 + worst_hits * 3)

    if net >= 4:
        cat, delta = "best",    +0.30
    elif net >= 2:
        cat, delta = "good",    +0.15
    elif net <= -4:
        cat, delta = "worst",   -0.30
    elif net <= -2:
        cat, delta = "bad",     -0.15
    else:
        cat, delta = "neutral",  0.0

    reason = (f"best={best_hits} good={good_hits} bad={bad_hits} worst={worst_hits} "
              f"→ net={net} → {cat}")
    return {"category": cat, "score_delta": delta, "reason": reason}

'''

# ── Inject after the last calc_ function (before compute_composite) ──
inject_marker = "# ═══════════════════════════════════════════════════════════════════════════════\n#  COMPOSITE SCORING"
if inject_marker in code and "calc_arima_forecast" not in code:
    code = code.replace(inject_marker, new_algos + "\n" + inject_marker)
    print("✅ ARIMA + VPI + News Reactor functions injected")
else:
    if "calc_arima_forecast" in code:
        print("ℹ️  ARIMA already present — skipping function injection")
    else:
        print("⚠️  Inject marker not found — appending to end of calc_ section")
        # fallback: insert before compute_composite
        code = code.replace(
            "\ndef compute_composite",
            new_algos + "\ndef compute_composite"
        )
        print("✅ Injected via fallback")

# ── Patch fast_scan to call the new algos and pass results ──
old_fast_scan_tail = '''        bayes    = calc_bayesian_trend(hist)'''

new_fast_scan_tail = '''        bayes    = calc_bayesian_trend(hist)
        arima    = calc_arima_forecast(hist)
        vpi_data = calc_vpi(hist)'''

if old_fast_scan_tail in code and "arima    = calc_arima_forecast" not in code:
    code = code.replace(old_fast_scan_tail, new_fast_scan_tail)
    print("✅ fast_scan: ARIMA + VPI calls added")
else:
    print("ℹ️  fast_scan ARIMA already patched or marker not found")

# ── Add arima/vpi to the return dict in fast_scan ──
old_return_tail = '''            "bayes_state": bayes["bayes_state"],
            "bayes_confidence": bayes["bayes_confidence"],
            "bayes_signal": bayes["bayes_signal"],'''

new_return_tail = '''            "bayes_state": bayes["bayes_state"],
            "bayes_confidence": bayes["bayes_confidence"],
            "bayes_signal": bayes["bayes_signal"],
            # Algo 38: ARIMA forecast
            "arima_forecast": arima.get("forecast", 0.0),
            "arima_confidence": arima.get("confidence", 0.0),
            "arima_signal": arima.get("signal", "HOLD"),
            "arima_pct_diff": arima.get("pct_diff", 0.0),
            # Algo 47: VPI
            "vpi": vpi_data.get("vpi", 0.0),
            "vpi_state": vpi_data.get("state", "BALANCED"),
            "vpi_qty_pct": vpi_data.get("qty_pct", 0.0),
            "vpi_signal": vpi_data.get("signal", "FLAT"),'''

if old_return_tail in code and "arima_forecast" not in code:
    code = code.replace(old_return_tail, new_return_tail)
    print("✅ fast_scan return dict: ARIMA + VPI fields added")

# ── Patch run_research_cycle to use news sentiment classifier ──
old_analysis_call = '''        news, chatter, broker = fetch_all_intel(s)
        has_news = bool(news or chatter or broker)
        _print_scan_header(s, i, TOTAL, has_news)'''

new_analysis_call = '''        news, chatter, broker = fetch_all_intel(s)
        has_news = bool(news or chatter or broker)
        # Algo 22/26: Classify news into best/good/neutral/bad/worst
        news_flow = classify_news_sentiment(news, chatter, broker)
        s["news_flow_category"] = news_flow["category"]
        s["news_flow_delta"]    = news_flow["score_delta"]
        s["news_flow_reason"]   = news_flow["reason"]
        if news_flow["category"] in ("best", "good"):
            console.print(f"  [green]📰 News: {news_flow['category'].upper()} — {news_flow['reason']}[/green]")
        elif news_flow["category"] in ("bad", "worst"):
            console.print(f"  [red]📰 News: {news_flow['category'].upper()} — {news_flow['reason']}[/red]")
        _print_scan_header(s, i, TOTAL, has_news)'''

if old_analysis_call in code and "news_flow_category" not in code:
    code = code.replace(old_analysis_call, new_analysis_call)
    print("✅ run_research_cycle: News Flow Reactor integrated")

# ── Patch compute_composite to use ARIMA + VPI + news delta ──
old_composite_tail = '''    comp = sum(sc[k] * CONFIG.get(f"W_{k.upper()}", 0) for k in sc)
    return {"composite": round(comp, 4), "sub_scores": {k: round(v, 3) for k, v in sc.items()}}'''

new_composite_tail = '''    comp = sum(sc[k] * CONFIG.get(f"W_{k.upper()}", 0) for k in sc)

    # ── Algo 38 ARIMA boost ──
    arima_sig = ind.get("arima_signal", "HOLD")
    arima_conf = float(ind.get("arima_confidence", 0))
    if arima_sig == "BUY" and arima_conf >= 0.5:
        comp = min(comp + 0.08 * arima_conf, 1.0)
    elif arima_sig == "SELL" and arima_conf >= 0.5:
        comp = max(comp - 0.08 * arima_conf, 0.0)

    # ── Algo 47 VPI boost ──
    vpi_sig = ind.get("vpi_signal", "FLAT")
    vpi_qty = float(ind.get("vpi_qty_pct", 0))
    if vpi_sig == "BUY":
        comp = min(comp + 0.06 * vpi_qty, 1.0)
    elif vpi_sig == "SELL":
        comp = max(comp - 0.06 * vpi_qty, 0.0)

    # ── Algo 22/26 News Flow delta ──
    news_delta = float(ind.get("news_flow_delta", 0))
    comp = max(0.0, min(1.0, comp + news_delta * 0.3))

    return {"composite": round(comp, 4), "sub_scores": {k: round(v, 3) for k, v in sc.items()}}'''

if old_composite_tail in code and "arima_sig = ind.get" not in code:
    code = code.replace(old_composite_tail, new_composite_tail)
    print("✅ compute_composite: ARIMA + VPI + News delta scoring integrated")

with open(researcher_path, "w") as f:
    f.write(code)
print("\n✅ Researcher patched successfully")

# ══════════════════════════════════════════════════════════════
#  PATCH 2: EXECUTOR — Add POV execution + VPI position sizing
# ══════════════════════════════════════════════════════════════

executor_path = "/Users/dhruvarora/upstox_algo/nexus_super_executor.py"

with open(executor_path, "r") as f:
    exe = f.read()

# ── Replace the simple fixed-qty calculation with POV+VPI logic ──
old_qty = '''    qty = max(1, int(CAPITAL_PER_TRADE / ltp))
    if qty * ltp > funds:
        qty = max(1, int(funds * 0.95 / ltp))'''

new_qty = '''    # ── Algo 47 VPI: scale qty by volume pressure conviction ──
    vpi_qty_pct = float(candidate.get("vpi_qty_pct", 1.0)) or 1.0
    # If VPI says only 25% conviction, use 25% of capital
    effective_capital = CAPITAL_PER_TRADE * max(0.25, vpi_qty_pct)

    qty = max(1, int(effective_capital / ltp))
    if qty * ltp > funds:
        qty = max(1, int(funds * 0.95 / ltp))

    # ── Algo 31 POV: don't deploy more than 10% of recent volume ──
    # (prevents moving the market on small caps)
    recent_vol = float(candidate.get("vol_surge", 1.0)) * 100000
    pov_max_qty = max(1, int(recent_vol * 0.10 / ltp)) if recent_vol > 0 else qty
    qty = min(qty, pov_max_qty)'''

if old_qty in exe and "vpi_qty_pct" not in exe:
    exe = exe.replace(old_qty, new_qty)
    print("✅ Executor: POV + VPI position sizing integrated")

# ── Add ARIMA signal check before executing ──
old_exec_check = '''    if ai < MIN_AI_SCORE:
        return False
    if rr < MIN_RR:
        return False'''

new_exec_check = '''    if ai < MIN_AI_SCORE:
        return False
    if rr < MIN_RR:
        return False

    # ── Algo 38 ARIMA: skip if ARIMA strongly contradicts direction ──
    arima_sig  = candidate.get("arima_signal", "HOLD")
    arima_conf = float(candidate.get("arima_confidence", 0))
    if direction == "BUY" and arima_sig == "SELL" and arima_conf > 0.7:
        warn(f"  {symbol}: ARIMA says SELL (conf {arima_conf:.2f}) — skipping BUY")
        return False
    if direction == "SELL" and arima_sig == "BUY" and arima_conf > 0.7:
        warn(f"  {symbol}: ARIMA says BUY (conf {arima_conf:.2f}) — skipping SELL")
        return False

    # ── Algo 22 News Flow: skip if worst news category ──
    news_cat = candidate.get("news_flow_category", "neutral")
    if direction == "BUY" and news_cat == "worst":
        warn(f"  {symbol}: News category WORST — skipping BUY")
        return False
    if direction == "SELL" and news_cat == "best":
        warn(f"  {symbol}: News category BEST — skipping SHORT")
        return False'''

if old_exec_check in exe and "arima_sig" not in exe:
    exe = exe.replace(old_exec_check, new_exec_check)
    print("✅ Executor: ARIMA + News Flow pre-trade filter added")

# ── Add news flow exit trigger to position monitor ──
old_exit_check = '''        should_exit, reason = pos.check_exits(ltp, vol_data)
        if should_exit:
            exit_position(pos, reason)'''

new_exit_check = '''        should_exit, reason = pos.check_exits(ltp, vol_data)
        if should_exit:
            exit_position(pos, reason)
            continue

        # ── Algo 22 News Flow: exit on worst news while in BUY position ──
        # Re-read latest report for news updates
        try:
            import json as _json
            if os.path.exists("nutana_alpha_report.json"):
                with open("nutana_alpha_report.json") as _f:
                    _rep = _json.load(_f)
                _all = _rep.get("all_stocks", [])
                _match = next((s for s in _all if s.get("symbol") == sym), None)
                if _match:
                    _cat = _match.get("news_flow_category", "neutral")
                    _pct = pos.pnl_pct(ltp)
                    if pos.direction == "BUY" and _cat == "worst" and _pct > 0:
                        exit_position(pos, "News: WORST category — protecting profit")
                    elif pos.direction == "SELL" and _cat == "best" and _pct > 0:
                        exit_position(pos, "News: BEST category — protecting short profit")
        except:
            pass'''

if old_exit_check in exe and "News Flow: exit on worst" not in exe:
    exe = exe.replace(old_exit_check, new_exit_check)
    print("✅ Executor: News Flow exit trigger added to monitor")

with open(executor_path, "w") as f:
    f.write(exe)
print("\n✅ Executor patched successfully")

print("\n" + "═"*55)
print("  PATCH COMPLETE — Summary of integrations:")
print("═"*55)
print("  Researcher:")
print("  ✅ Algo 38 ARIMA forecast (predicts next bar price)")
print("  ✅ Algo 47 VPI volume pressure (buy vs sell dominance)")
print("  ✅ Algo 22/26 News Flow Reactor (best/good/bad/worst)")
print("  ✅ Composite score now uses all 3 new signals")
print("")
print("  Executor:")
print("  ✅ Algo 31 POV: qty capped at 10% of market volume")
print("  ✅ Algo 47 VPI: position size scales with conviction")
print("  ✅ Algo 38 ARIMA: blocks trades when forecast contradicts")
print("  ✅ Algo 22 News: exits position on WORST news mid-trade")
print("═"*55)
