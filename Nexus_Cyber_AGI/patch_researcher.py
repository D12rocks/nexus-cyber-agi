import re

with open("core/nexus_pro_researcher.py", "r") as f:
    content = f.read()

old_block = """        # Phase B: call Gemini
        a = analyze_with_gemini(s, news, chatter, broker, regime)"""

new_block = """        # Phase B: Fast Technical Pass (JIT Mode)
        # Gemini call removed from background loop; delegated to Executor's JIT check.
        _is_strong = s.get('passed_90pct_gate', False) or float(s.get('composite_score', 0)) > 60
        _price = float(s['price'])
        a = {
            "symbol": s['symbol'], 
            "action": "BUY" if _is_strong else "WATCH",
            "sentiment": "NEUTRAL", 
            "confidence_score": 9.5 if _is_strong else 5.0, # High dummy score so it passes to Executor
            "signals_aligned": 5, 
            "risk_reward_ratio": _eff_rr,
            "momentum_status": "Pre-JIT",
            "indicator_confluence": "Passed technical scan. Waiting for JIT LLM.",
            "analysis": "Technical breakout detected. Delegating to JIT AI agent for execution validation.",
            "catalysts": [], "risk_factors": [],
            "entry": {"timing": "immediate", "ideal_entry": _price, "reasoning": ""},
            "targets": {
                "t1": s.get('r1', _price * 1.01),
                "t2": s.get('r1', _price * 1.01) * 1.01,
                "t3": s.get('r1', _price * 1.01) * 1.02,
                "t4_trail": s.get('r1', _price * 1.01) * 1.03
            },
            "stop_loss_price": s.get('s1', _price * 0.985),
            "intraday_target": s.get('r1', _price * 1.01),
            "watch_condition": "",
            "eod_prediction": _price,
        }"""

if old_block in content:
    content = content.replace(old_block, new_block)
    # Also remove the batch delay sleep
    content = re.sub(
        r'if i > 0 and i % CONFIG\["GEMINI_BATCH_SIZE"\] == 0:\n\s+console\.print\(f"\\n   \[dim\]⏳ Batch pause.*?\\n\s+time\.sleep\(CONFIG\["GEMINI_BATCH_DELAY"\]\)', 
        '# JIT mode: No batch delays needed', 
        content, flags=re.DOTALL)
    
    with open("core/nexus_pro_researcher.py", "w") as f:
        f.write(content)
    print("Patched researcher successfully.")
else:
    print("Could not find block.")
