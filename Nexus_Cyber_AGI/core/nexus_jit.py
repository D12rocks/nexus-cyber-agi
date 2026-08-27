import sys
import os
import json
import traceback
from datetime import datetime
from rich.console import Console

console = Console()

def run_jit_check(symbol, regime="RANGING"):
    """
    Agentic Just-In-Time LLM check.
    Takes a symbol, instantly runs the technical scan, fetches news, and runs it through Gemini.
    Returns: (is_approved, ai_score, reason, action, confidence_score, risk_multiplier, stop_loss, targets)
    """
    try:
        from nexus_pro_researcher import fast_scan, enrich_stock, fetch_all_intel, analyze_with_gemini, compute_ai_score
        
        console.print(f"[bold cyan]🚀 LLM: Booting LLM Agent for {symbol}...[/]")
        
        yf_symbol = symbol if symbol.endswith(".NS") else f"{symbol}.NS"
        
        # 1. Technical scan
        stock_data = fast_scan(yf_symbol)
        if stock_data is None:
            return False, 0.0, "LLM Failed: No technical data", "SKIP", 0, 1.0, None, {}
            
        stock_data = enrich_stock(stock_data)
        
        # 2. Intel fetch (News, Chatter, Broker)
        console.print(f"[dim]LLM: Fetching live intel for {symbol}...[/]")
        news_text, chatter_text, broker_text = fetch_all_intel(stock_data)
        
        # 3. Gemini LLM Analysis
        console.print(f"[bold yellow]🧠 LLM: Querying Gemini for {symbol}...[/]")
        analysis = analyze_with_gemini(stock_data, news_text, chatter_text, broker_text, regime)
        
        ai_score = compute_ai_score(stock_data, analysis)
        
        if analysis is None:
            return False, 0.0, "LLM Error: API request failed or returned empty analysis.", "SKIP", 0, 1.0, None, {}
            
        action = analysis.get("action", "SKIP")
        reason = analysis.get("reason", analysis.get("analysis", "No reason provided by LLM."))
        confidence = analysis.get("confidence_score", 0)
        risk_multiplier = float(analysis.get("risk_multiplier", 1.0))
        stop_loss = analysis.get("stop_loss_price")
        targets = analysis.get("targets", {})
        
        console.print(f"[bold green]✅ LLM Result:[/] {action} (Score: {ai_score}) - Risk Mult: {risk_multiplier}x")
        
        is_approved = (action == "BUY" and ai_score >= 7.0)
        
        return is_approved, ai_score, reason, action, confidence, risk_multiplier, stop_loss, targets
        
    except Exception as e:
        console.print(f"[bold red]❌ LLM Error for {symbol}: {e}[/]")
        traceback.print_exc()
        return False, 0.0, f"LLM Error: {e}", "SKIP", 0, 1.0, None, {}

if __name__ == "__main__":
    if len(sys.argv) > 1:
        sym = sys.argv[1]
        run_jit_check(sym)
    else:
        print("Usage: python nexus_jit.py <SYMBOL>")
