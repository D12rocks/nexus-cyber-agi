with open("core/nexus_jit.py", "r") as f:
    content = f.read()

old_block = """        action = analysis.get("action", "SKIP")
        reason = analysis.get("reason", "No reason provided by LLM.")
        confidence = analysis.get("confidence_score", 0)
        
        console.print(f"[bold green]✅ JIT Result:[/bold green] {action} (Score: {ai_score}) - {reason}")
        
        is_approved = (action == "BUY" and ai_score >= 7.0)
        
        return is_approved, ai_score, reason, action, confidence"""

new_block = """        action = analysis.get("action", "SKIP")
        reason = analysis.get("reason", analysis.get("analysis", "No reason provided by LLM."))
        confidence = analysis.get("confidence_score", 0)
        risk_multiplier = float(analysis.get("risk_multiplier", 1.0))
        stop_loss = analysis.get("stop_loss_price")
        targets = analysis.get("targets", {})
        
        console.print(f"[bold green]✅ JIT Result:[/bold green] {action} (Score: {ai_score}) - Risk Mult: {risk_multiplier}x")
        
        is_approved = (action == "BUY" and ai_score >= 7.0)
        
        return is_approved, ai_score, reason, action, confidence, risk_multiplier, stop_loss, targets"""

old_return_fail = 'return False, 0.0, "JIT Failed: No technical data", "SKIP", 0'
new_return_fail = 'return False, 0.0, "JIT Failed: No technical data", "SKIP", 0, 1.0, None, {}'

old_return_err = 'return False, 0.0, f"JIT Error: {e}", "SKIP", 0'
new_return_err = 'return False, 0.0, f"JIT Error: {e}", "SKIP", 0, 1.0, None, {}'

content = content.replace(old_block, new_block).replace(old_return_fail, new_return_fail).replace(old_return_err, new_return_err)

with open("core/nexus_jit.py", "w") as f:
    f.write(content)
print("Patched JIT returns successfully.")
