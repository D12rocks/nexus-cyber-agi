import re

with open("core/nexus_pro_executor.py", "r") as f:
    content = f.read()

old_block = """    # ── AGENTIC JIT CHECK (JUST-IN-TIME LLM VALIDATION) ──────────────────
    info(f"  🧠 [JIT] Initiating Just-In-Time LLM check for {symbol}...")
    is_approved, jit_ai, jit_reason, jit_action, jit_conf = run_jit_check(symbol, os.getenv("CURRENT_REGIME", "RANGING"))
    if not is_approved:
        warn(f"  🔴 [JIT REJECTED] {symbol}: {jit_reason}")
        return False
        
    info(f"  ✅ [JIT APPROVED] {symbol} ({jit_action} | Score: {jit_ai}) - {jit_reason}")
    candidate["ai_score"] = jit_ai
    candidate["confidence_score"] = jit_conf
    candidate["action"] = jit_action
    
    # Update Brain so Dashboard matrix gets the JIT thesis
    if _BRAIN_INSTANCE:
        _BRAIN_INSTANCE.update_signal({
            "symbol": symbol,
            "action": jit_action,
            "reason": jit_reason,
            "confidence_score": jit_conf,
            "strategy": "JIT Execution"
        })
        
    direction = jit_action
    ai = float(jit_ai)
    if 0 < ai <= 1.0: ai *= 10
    rr = float(candidate.get("risk_reward_ratio") or candidate.get("rr") or 0)

    # ── GLOBAL KILL SWITCH CHECK ─────────────────────────────────"""

new_block = """    # ── AGENTIC JIT CHECK (JUST-IN-TIME LLM VALIDATION) ──────────────────
    info(f"  🧠 [JIT] Initiating Just-In-Time LLM check for {symbol}...")
    jit_res = run_jit_check(symbol, os.getenv("CURRENT_REGIME", "RANGING"))
    
    # Handle both old and new returns gracefully
    is_approved = jit_res[0]
    jit_ai = jit_res[1]
    jit_reason = jit_res[2]
    jit_action = jit_res[3]
    jit_conf = jit_res[4]
    jit_risk_mult = jit_res[5] if len(jit_res) > 5 else 1.0
    jit_sl = jit_res[6] if len(jit_res) > 6 else None
    jit_targets = jit_res[7] if len(jit_res) > 7 else {}
    
    if not is_approved:
        warn(f"  🔴 [JIT REJECTED] {symbol}: {jit_reason}")
        return False
        
    info(f"  ✅ [JIT APPROVED] {symbol} ({jit_action} | Score: {jit_ai} | Risk Mult: {jit_risk_mult}x)")
    
    # Override candidate with JIT findings
    candidate["ai_score"] = jit_ai
    candidate["confidence_score"] = jit_conf
    candidate["action"] = jit_action
    if jit_sl is not None: candidate["stop_loss_price"] = jit_sl
    if jit_targets: candidate["targets"] = jit_targets
    
    # Apply risk multiplier to confidence for calc_qty sizing
    ai = float(jit_ai) * jit_risk_mult
    if 0 < ai <= 1.0: ai *= 10
    candidate["ai_score"] = ai # Override for sizing
    
    # Update Brain so Dashboard matrix gets the JIT thesis
    if _BRAIN_INSTANCE:
        _BRAIN_INSTANCE.update_signal({
            "symbol": symbol,
            "action": jit_action,
            "reason": f"[Risk {jit_risk_mult}x] {jit_reason}",
            "confidence_score": jit_conf,
            "strategy": "JIT Execution"
        })
        
    direction = jit_action
    rr = float(candidate.get("risk_reward_ratio") or candidate.get("rr") or 0)

    # ── GLOBAL KILL SWITCH CHECK ─────────────────────────────────"""

if old_block in content:
    content = content.replace(old_block, new_block)
    with open("core/nexus_pro_executor.py", "w") as f:
        f.write(content)
    print("Patched Executor JIT integration successfully.")
else:
    print("Could not find block.")
