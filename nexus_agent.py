#!/usr/bin/env python3
"""
NEXUS ALPHA AGENT
=================
Chat-driven agentic trading assistant.
Talk to it in plain English. It executes trades, checks positions,
researches stocks, and manages your portfolio.

Usage:
    python nexus_agent.py              # Interactive chat
    python nexus_agent.py --auto       # Auto-trade mode (no chat, just runs)
"""

import os, json, sys, time, requests
from datetime import datetime, timezone, timedelta
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv("nexus_alpha/.env")
load_dotenv()

# ══════════════════════════════════════════
#  CONFIG
# ══════════════════════════════════════════
OPENALGO_HOST  = os.getenv("OPENALGO_HOST", "http://140.245.9.0:5000").rstrip("/")
OPENALGO_BASE  = os.getenv("OPENALGO_BASE", f"{OPENALGO_HOST}/api/v1").rstrip("/")
OPENALGO_KEY   = os.getenv("OPENALGO_API_KEY", "")
OPENAI_KEY     = os.getenv("OPENAI_API_KEY", "")
REPORT_FILE    = "nutana_alpha_report.json"
PAPER_MODE     = os.getenv("PAPER_TRADING", "false").lower() == "true"
CAPITAL        = float(os.getenv("TOTAL_CAPITAL", "4852.68"))

client = OpenAI(api_key=OPENAI_KEY)

# Colors
G="\033[92m"; R="\033[91m"; Y="\033[93m"; C="\033[96m"
W="\033[97m"; B="\033[1m"; NC="\033[0m"; DIM="\033[2m"

# In-memory position tracker (persists during session)
_positions = {}
_trade_log = []

# ══════════════════════════════════════════
#  HELPERS
# ══════════════════════════════════════════
def ist():
    return datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)

def ts():
    return ist().strftime("%H:%M:%S")

def is_market_open():
    if PAPER_MODE:
        return True
    t = ist()
    if t.weekday() >= 5:
        return False
    return t.replace(hour=9,minute=15,second=0,microsecond=0) <= t <= t.replace(hour=15,minute=30,second=0,microsecond=0)

def _openalgo(endpoint, payload={}):
    try:
        payload["apikey"] = OPENALGO_KEY
        r = requests.post(f"{OPENALGO_BASE}/{endpoint}", json=payload, timeout=10)
        return r.json()
    except Exception as e:
        return {"status": "error", "message": str(e)}

def _get_ltp(symbol):
    """Get live price — OpenAlgo first, fallback to yfinance."""
    try:
        d = _openalgo("quotes", {"symbol": symbol, "exchange": "NSE"})
        if d.get("status") == "success":
            return float(d["data"]["ltp"])
    except:
        pass
    try:
        import yfinance as yf
        h = yf.Ticker(f"{symbol}.NS").history(period="2d", interval="5m")
        if len(h) > 0:
            return float(h["Close"].dropna().iloc[-1])
    except:
        pass
    return 0.0

# ══════════════════════════════════════════
#  TOOL FUNCTIONS (called by GPT)
# ══════════════════════════════════════════

def tool_get_positions():
    """Return all open positions with live P&L."""
    if not _positions:
        return {"positions": [], "total_pnl": 0, "count": 0}
    
    result = []
    total_pnl = 0
    for sym, pos in _positions.items():
        if pos["status"] != "OPEN":
            continue
        ltp = _get_ltp(sym)
        if ltp <= 0:
            ltp = pos["entry"]
        pnl = (ltp - pos["entry"]) * pos["qty"] if pos["direction"] == "BUY" else (pos["entry"] - ltp) * pos["qty"]
        pct = (ltp - pos["entry"]) / pos["entry"] * 100 if pos["direction"] == "BUY" else (pos["entry"] - ltp) / pos["entry"] * 100
        total_pnl += pnl
        result.append({
            "symbol": sym,
            "direction": pos["direction"],
            "entry": pos["entry"],
            "ltp": ltp,
            "qty": pos["qty"],
            "pnl": round(pnl, 2),
            "pnl_pct": round(pct, 2),
            "sl": pos["sl"],
            "t1": pos["t1"],
            "order_id": pos.get("order_id", "?")
        })
    return {"positions": result, "total_pnl": round(total_pnl, 2), "count": len(result)}


def tool_place_trade(symbol: str, action: str, qty: int = 0, capital: float = 0):
    """Place a BUY or SELL order. qty OR capital must be provided."""
    symbol = symbol.upper().strip()
    action = action.upper()
    
    if action not in ("BUY", "SELL"):
        return {"success": False, "error": "action must be BUY or SELL"}
    
    if not is_market_open() and not PAPER_MODE:
        return {"success": False, "error": "Market is closed. Enable PAPER_TRADING=true to trade after hours."}
    
    ltp = _get_ltp(symbol)
    if ltp <= 0:
        return {"success": False, "error": f"Could not get price for {symbol}"}
    
    if qty <= 0 and capital > 0:
        qty = max(1, int(capital / ltp))
    elif qty <= 0:
        qty = max(1, int(4000 / ltp))  # default ₹4000
    
    # Get funds check
    funds_data = _openalgo("funds", {})
    funds = float(funds_data.get("data", {}).get("availablecash", CAPITAL)) if funds_data.get("status") == "success" else CAPITAL
    
    if action == "BUY" and ltp > funds:
        return {"success": False, "error": f"{symbol} costs ₹{ltp:.2f}/share but only ₹{funds:.0f} available"}
    
    payload = {
        "strategy": "NEXUS_ALPHA",
        "symbol": symbol,
        "exchange": "NSE",
        "action": action,
        "product": "CNC" if PAPER_MODE else "MIS",
        "pricetype": "MARKET",
        "quantity": str(qty),
        "price": "0",
        "trigger_price": "0",
        "disclosed_quantity": "0",
    }
    resp = _openalgo("placeorder", payload)
    success = resp.get("status") == "success"
    oid = resp.get("data", {}).get("orderid", "?") if success else None
    if not success:
        return {"success": False, "error": resp.get("message", str(resp))}
    
    # Track position
    if action == "BUY":
        atr = ltp * 0.015
        _positions[symbol] = {
            "symbol": symbol,
            "direction": "BUY",
            "entry": ltp,
            "qty": qty,
            "sl": round(ltp - 1.5 * atr, 2),
            "t1": round(ltp + 1.0 * atr, 2),
            "t2": round(ltp + 2.0 * atr, 2),
            "t3": round(ltp + 3.0 * atr, 2),
            "status": "OPEN",
            "order_id": oid,
            "entered_at": ts()
        }
    elif symbol in _positions:
        _positions[symbol]["status"] = "CLOSED"
    
    _trade_log.append({
        "time": ts(), "symbol": symbol, "action": action,
        "qty": qty, "price": ltp, "order_id": oid
    })
    
    return {
        "success": True,
        "order_id": oid,
        "symbol": symbol,
        "action": action,
        "qty": qty,
        "price": ltp,
        "total_value": round(ltp * qty, 2),
        "paper": PAPER_MODE
    }


def tool_exit_position(symbol: str, reason: str = "Manual exit"):
    """Exit a specific open position."""
    symbol = symbol.upper().strip()
    
    if symbol not in _positions or _positions[symbol]["status"] != "OPEN":
        return {"success": False, "error": f"No open position found for {symbol}"}
    
    pos = _positions[symbol]
    exit_action = "SELL" if pos["direction"] == "BUY" else "BUY"
    
    result = tool_place_trade(symbol, exit_action, qty=pos["qty"])
    if result["success"]:
        ltp = result["price"]
        pnl = (ltp - pos["entry"]) * pos["qty"] if pos["direction"] == "BUY" else (pos["entry"] - ltp) * pos["qty"]
        _positions[symbol]["status"] = "CLOSED"
        return {
            "success": True,
            "symbol": symbol,
            "entry": pos["entry"],
            "exit": ltp,
            "pnl": round(pnl, 2),
            "reason": reason
        }
    return result


def tool_exit_all(reason: str = "Manual exit all"):
    """Exit all open positions."""
    open_pos = [s for s, p in _positions.items() if p["status"] == "OPEN"]
    if not open_pos:
        return {"success": True, "message": "No open positions to exit", "exits": []}
    
    exits = []
    for symbol in open_pos:
        result = tool_exit_position(symbol, reason)
        exits.append(result)
    
    total_pnl = sum(e.get("pnl", 0) for e in exits if e.get("success"))
    return {"success": True, "exits": exits, "total_pnl": round(total_pnl, 2)}


def tool_research_stock(symbol: str):
    """Quick research on a stock using yfinance + indicators."""
    symbol = symbol.upper().strip()
    try:
        import yfinance as yf
        import numpy as np
        
        ticker = yf.Ticker(f"{symbol}.NS")
        hist = ticker.history(period="3mo", interval="1d")
        
        if len(hist) < 20:
            return {"error": f"Not enough data for {symbol}"}
        
        close = hist["Close"].values
        vol   = hist["Volume"].values
        
        # Basic indicators
        ltp = float(close[-1])
        pct_1d = (close[-1] - close[-2]) / close[-2] * 100
        pct_5d = (close[-1] - close[-5]) / close[-5] * 100
        
        # RSI
        delta = np.diff(close)
        gain  = np.where(delta > 0, delta, 0)
        loss  = np.where(delta < 0, -delta, 0)
        avg_gain = np.mean(gain[-14:])
        avg_loss = np.mean(loss[-14:])
        rs   = avg_gain / max(avg_loss, 0.001)
        rsi  = 100 - 100 / (1 + rs)
        
        # Volume
        avg_vol = np.mean(vol[-20:])
        vol_ratio = vol[-1] / max(avg_vol, 1)
        
        # EMA
        ema9  = float(hist["Close"].ewm(span=9).mean().iloc[-1])
        ema21 = float(hist["Close"].ewm(span=21).mean().iloc[-1])
        
        # ATR
        tr = [abs(close[i] - close[i-1]) for i in range(1, len(close))]
        atr = float(np.mean(tr[-14:]))
        
        # Simple signal
        bullish_signals = 0
        if rsi < 40: bullish_signals += 1
        if ltp > ema9: bullish_signals += 1
        if ema9 > ema21: bullish_signals += 1
        if vol_ratio > 1.5: bullish_signals += 1
        if pct_1d > 0: bullish_signals += 1
        
        signal = "STRONG BUY" if bullish_signals >= 4 else "BUY" if bullish_signals >= 3 else "WATCH" if bullish_signals >= 2 else "AVOID"
        
        return {
            "symbol": symbol,
            "ltp": round(ltp, 2),
            "pct_1d": round(pct_1d, 2),
            "pct_5d": round(pct_5d, 2),
            "rsi": round(rsi, 1),
            "ema9": round(ema9, 2),
            "ema21": round(ema21, 2),
            "vol_ratio": round(vol_ratio, 2),
            "atr": round(atr, 2),
            "bullish_signals": f"{bullish_signals}/5",
            "signal": signal,
            "sl_suggestion": round(ltp - 1.5 * atr, 2),
            "t1_suggestion": round(ltp + 1.0 * atr, 2),
            "t2_suggestion": round(ltp + 2.0 * atr, 2),
        }
    except Exception as e:
        return {"error": str(e)}


def tool_get_orderbook():
    """Get today's actual orders from OpenAlgo orderbook."""
    d = _openalgo("orderbook", {})
    if d.get("status") == "success":
        orders = d.get("data", [])
        return {"orders": orders[:20], "count": len(orders)}
    return {"error": "Could not fetch orderbook"}


def tool_get_report():
    """Get latest researcher report — top BUY signals."""
    try:
        if not os.path.exists(REPORT_FILE):
            return {"error": "No report found. Start the researcher first."}
        with open(REPORT_FILE) as f:
            report = json.load(f)
        
        age_secs = time.time() - os.path.getmtime(REPORT_FILE)
        
        buys = report.get("buy_candidates", [])
        sells = report.get("sell_candidates", [])
        
        return {
            "cycle": report.get("cycle", 0),
            "vix": report.get("vix", 0),
            "trading_mode": report.get("trading_mode", "UNKNOWN"),
            "report_age_minutes": round(age_secs / 60, 1),
            "buy_candidates": [{
                "symbol": c.get("symbol"),
                "ai_score": c.get("ai_score"),
                "rr": c.get("risk_reward_ratio"),
                "entry": c.get("current_price"),
                "sl": c.get("stop_loss_price"),
                "t1": c.get("targets", {}).get("t1"),
                "catalyst": c.get("catalyst", "")[:100]
            } for c in buys[:5]],
            "sell_candidates": [c.get("symbol") for c in sells[:3]],
            "watch_count": len(report.get("watch_list", [])),
        }
    except Exception as e:
        return {"error": str(e)}


def tool_get_funds():
    """Get available funds/margin."""
    d = _openalgo("funds", {"broker": "upstox"})
    if d.get("status") == "success":
        data = d["data"]
        return {
            "available_cash": float(data.get("availablecash", 0)),
            "collateral": float(data.get("collateral", 0)),
            "used_margin": float(data.get("utiliseddebits", 0)),
            "note": "Bridged Upstox session active."
        }
    return {
        "error": "Could not fetch funds.",
        "reason": d.get("message", "Unknown error"),
        "suggestion": "Run 'diagnostic' command to check connection."
    }


def tool_check_bridge_health():
    """Verify if SSH tunnel, OpenAlgo, and Upstox session are all functional."""
    results = {}
    
    # 1. Local OpenAlgo port check
    try:
        r = requests.get(f"{OPENALGO_HOST}/", timeout=5)
        results["openalgo_listener"] = "UP" if r.status_code == 200 else f"ERROR {r.status_code}"
    except Exception as e:
        results["openalgo_listener"] = f"CRITICAL: {e}"
        
    # 2. Broker Funds (Session Check)
    try:
        f_data = _openalgo("funds", {"broker": "upstox"})
        if f_data.get("status") == "success":
            results["upstox_session"] = "ACTIVE"
            results["available_funds"] = f_data["data"].get("availablecash", 0)
        else:
            results["upstox_session"] = f"FAILED: {f_data.get('message', 'No session')}"
    except:
        results["upstox_session"] = "UNREACHABLE"
        
    # 3. Report file check
    results["researcher_report"] = "FRESH" if os.path.exists(REPORT_FILE) and (time.time() - os.path.getmtime(REPORT_FILE)) < 3600 else "STALE/MISSING"
    
    return results


def tool_set_sl(symbol: str, sl_price: float):
    """Update stop loss for an open position."""
    symbol = symbol.upper()
    if symbol not in _positions or _positions[symbol]["status"] != "OPEN":
        return {"error": f"No open position for {symbol}"}
    old_sl = _positions[symbol]["sl"]
    _positions[symbol]["sl"] = sl_price
    return {"success": True, "symbol": symbol, "old_sl": old_sl, "new_sl": sl_price}


def tool_pnl_summary():
    """Full P&L summary — open + closed positions."""
    open_pos   = [p for p in _positions.values() if p["status"] == "OPEN"]
    closed_pos = [p for p in _positions.values() if p["status"] == "CLOSED"]
    
    open_pnl = 0
    open_details = []
    for pos in open_pos:
        ltp = _get_ltp(pos["symbol"]) or pos["entry"]
        pnl = (ltp - pos["entry"]) * pos["qty"] if pos["direction"] == "BUY" else (pos["entry"] - ltp) * pos["qty"]
        open_pnl += pnl
        open_details.append({"symbol": pos["symbol"], "pnl": round(pnl, 2)})
    
    closed_pnl = sum(
        t.get("pnl", 0) for t in _trade_log if t.get("action") in ("SELL", "BUY") 
    ) if _trade_log else 0
    
    return {
        "open_positions": len(open_pos),
        "open_pnl": round(open_pnl, 2),
        "closed_trades": len(closed_pos),
        "total_pnl": round(open_pnl + closed_pnl, 2),
        "trade_log_count": len(_trade_log),
        "open_details": open_details,
        "paper_mode": PAPER_MODE,
    }

# ══════════════════════════════════════════
#  TOOL DEFINITIONS FOR GPT
# ══════════════════════════════════════════
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_positions",
            "description": "Get all open positions with live P&L",
            "parameters": {"type": "object", "properties": {}, "required": []}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "place_trade",
            "description": "Place a BUY or SELL order for a stock",
            "parameters": {
                "type": "object",
                "properties": {
                    "symbol": {"type": "string", "description": "NSE stock symbol e.g. OLAELEC, SAMMAANCAP"},
                    "action": {"type": "string", "enum": ["BUY", "SELL"]},
                    "qty": {"type": "integer", "description": "Number of shares. Leave 0 to auto-calculate from capital."},
                    "capital": {"type": "number", "description": "Capital in INR to deploy. Used if qty=0."}
                },
                "required": ["symbol", "action"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "exit_position",
            "description": "Exit a specific open position",
            "parameters": {
                "type": "object",
                "properties": {
                    "symbol": {"type": "string"},
                    "reason": {"type": "string", "description": "Reason for exit"}
                },
                "required": ["symbol"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "exit_all",
            "description": "Exit all open positions at once",
            "parameters": {
                "type": "object",
                "properties": {
                    "reason": {"type": "string"}
                },
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "research_stock",
            "description": "Quick technical analysis and signal for any NSE stock",
            "parameters": {
                "type": "object",
                "properties": {
                    "symbol": {"type": "string", "description": "NSE stock symbol"}
                },
                "required": ["symbol"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_report",
            "description": "Get latest researcher report with top BUY/SELL signals",
            "parameters": {"type": "object", "properties": {}, "required": []}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_funds",
            "description": "Get available cash and margin from broker",
            "parameters": {"type": "object", "properties": {}, "required": []}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "set_sl",
            "description": "Update stop loss price for an open position",
            "parameters": {
                "type": "object",
                "properties": {
                    "symbol": {"type": "string"},
                    "sl_price": {"type": "number", "description": "New stop loss price"}
                },
                "required": ["symbol", "sl_price"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "pnl_summary",
            "description": "Get complete P&L summary for today",
            "parameters": {"type": "object", "properties": {}, "required": []}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "check_bridge_health",
            "description": "Verify the status of the SSH tunnel, OpenAlgo server, and Upstox session",
            "parameters": {"type": "object", "properties": {}, "required": []}
        }
    }
]

TOOL_MAP = {
    "get_positions":  tool_get_positions,
    "place_trade":    tool_place_trade,
    "exit_position":  tool_exit_position,
    "exit_all":       tool_exit_all,
    "research_stock": tool_research_stock,
    "get_report":     tool_get_report,
    "get_funds":      tool_get_funds,
    "set_sl":         tool_set_sl,
    "pnl_summary":    tool_pnl_summary,
    "get_orderbook":  tool_get_orderbook,
    "check_bridge_health": tool_check_bridge_health,
}

# ══════════════════════════════════════════
#  AGENT LOOP
# ══════════════════════════════════════════
SYSTEM_PROMPT = f"""You are NEXUS, an autonomous AI trading agent for Indian equity markets (NSE).
You manage the user's trading account — placing orders, monitoring positions, researching stocks, and providing market intelligence.

Current state:
- Broker: Upstox via OpenAlgo (localhost:5000)
- Mode: {"📝 PAPER TRADING (simulated)" if PAPER_MODE else "🔴 LIVE TRADING (real money)"}
- Capital: ₹{CAPITAL:,.2f}
- Market: {"OPEN" if is_market_open() else "CLOSED"}
- Time: {ist().strftime("%H:%M IST")}

Rules:
- Always confirm before placing LIVE trades (not paper trades)
- Be concise and direct — trader-style communication
- Show P&L in ₹ always
- If user says "buy X" assume NSE, MIS intraday product
- Default capital per trade: ₹4,000
- Always use function calls — never hallucinate trade results
"""

def run_agent(user_message: str, history: list) -> str:
    """Run one agent turn — may call multiple tools."""
    history.append({"role": "user", "content": user_message})
    
    messages = [{"role": "system", "content": SYSTEM_PROMPT}] + history
    
    while True:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=messages,
            tools=TOOLS,
            tool_choice="auto",
            temperature=0.1,
        )
        
        msg = response.choices[0].message
        
        # No tool calls — final response
        if not msg.tool_calls:
            reply = msg.content or ""
            history.append({"role": "assistant", "content": reply})
            return reply
        
        # Execute tool calls
        messages.append(msg)
        
        for tc in msg.tool_calls:
            fn_name = tc.function.name
            fn_args = json.loads(tc.function.arguments)
            
            print(f"{DIM}  ⚙ calling {fn_name}({', '.join(f'{k}={v}' for k,v in fn_args.items())}){NC}")
            
            if fn_name in TOOL_MAP:
                result = TOOL_MAP[fn_name](**fn_args)
            else:
                result = {"error": f"Unknown tool: {fn_name}"}
            
            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": json.dumps(result)
            })


def main():
    print(f"\n{B}{C}{'═'*60}{NC}")
    print(f"{B}{C}  NEXUS ALPHA AGENT  {'�� PAPER' if PAPER_MODE else '🔴 LIVE'}{NC}")
    print(f"{B}{C}  Your AI trading assistant — type anything{NC}")
    print(f"{B}{C}  Examples:{NC}")
    print(f"{DIM}    buy 100 TTML{NC}")
    print(f"{DIM}    exit all positions{NC}")
    print(f"{DIM}    research TATACHEM{NC}")
    print(f"{DIM}    show me top signals from researcher{NC}")
    print(f"{DIM}    what's my P&L today{NC}")
    print(f"{DIM}    set stop loss for OLAELEC to 25.50{NC}")
    print(f"{B}{C}{'═'*60}{NC}\n")
    
    history = []
    
    while True:
        try:
            user_input = input(f"{B}{G}You → {NC}").strip()
            if not user_input:
                continue
            if user_input.lower() in ("exit", "quit", "q", "bye"):
                print(f"\n{Y}NEXUS signing off. Positions remain open.{NC}\n")
                break
            
            print(f"{DIM}  thinking...{NC}")
            reply = run_agent(user_input, history)
            print(f"\n{B}{C}NEXUS → {NC}{reply}\n")
            
        except KeyboardInterrupt:
            print(f"\n{Y}Ctrl+C caught. Type 'exit' to quit.{NC}\n")
        except Exception as e:
            print(f"{R}Error: {e}{NC}\n")


if __name__ == "__main__":
    main()
