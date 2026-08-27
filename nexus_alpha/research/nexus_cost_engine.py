import sys
import os
import math

# Add the current directory to sys.path to handle imports when run from root
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

try:
    from nexus_config import *
except ImportError:
    # Fallback for other environments
    pass

def estimate_total_costs(buy_price, sell_price, qty, is_intraday=True):
    """
    Calculates exact real-world charges for Upstox (Intraday/MIS).
    Includes: Brokerage, STT, Exchange Txn, SEBI, GST, Stamp Duty, and Slippage.
    """
    turnover = (buy_price + sell_price) * qty
    
    # 1. Brokerage (Upstox: lower of 0.05% or ₹20 per side)
    side_1_brk = min(buy_price * qty * 0.0005, BROKERAGE_FLAT)
    side_2_brk = min(sell_price * qty * 0.0005, BROKERAGE_FLAT)
    total_brokerage = side_1_brk + side_2_brk
    
    # 2. STT (0.025% on Sell side only for Intraday)
    total_stt = sell_price * qty * STT_SELL_RATE
    
    # 3. Exchange Transaction Charges (NSE: 0.00345% each side)
    total_exchange = turnover * EXCHANGE_TXN_RATE
    
    # 4. SEBI Charges (0.0001% each side)
    total_sebi = turnover * SEBI_FEE_RATE
    
    # 5. GST (18% on Brokerage + Exchange + SEBI)
    total_gst = (total_brokerage + total_exchange + total_sebi) * GST_RATE
    
    # 6. Stamp Duty (0.003% on Buy side for Intraday)
    total_stamp = buy_price * qty * STAMP_DUTY_BUY_RATE
    
    # 7. Estimated Slippage (0.1% per side)
    total_slippage = turnover * (EST_SLIPPAGE_PCT / 100.0)
    
    total_charges = total_brokerage + total_stt + total_exchange + total_sebi + total_gst + total_stamp + total_slippage
    
    return {
        "brokerage": round(total_brokerage, 2),
        "stt": round(total_stt, 2),
        "exchange": round(total_exchange, 2),
        "gst": round(total_gst, 2),
        "slippage": round(total_slippage, 2),
        "total": round(total_charges, 2),
        "per_share": round(total_charges / qty, 2) if qty > 0 else 0
    }

def calc_expected_value(candidate, capital=CAPITAL_PER_TRADE):
    """
    Calculates Expected Value (EV) of a trade after all costs.
    EV = (WinProb * AvgProfit) - (LossProb * AvgLoss) - TotalCosts
    """
    price = float(candidate.get("price", candidate.get("current_price", 0)))
    if price <= 0: return {"net_ev": 0.0, "is_viable": False}
    
    qty = math.floor((capital * MARGIN_MULTIPLIER) / price)
    if qty <= 0: return {"net_ev": 0.0, "is_viable": False}
    
    # 🎯 DYNAMIC ATR-BASED TARGETS (Jack of All Trades Precision)
    atr = float(candidate.get("atr", price * 0.015)) # Fallback to 1.5% if ATR missing
    
    # Target = Price + 2.5 * ATR (Balanced momentum)
    # SL = Price - 1.5 * ATR (Tight protection)
    atr_target = price + (2.5 * atr)
    atr_stop   = price - (1.5 * atr)
    
    # Use the more conservative of the fixed vs ATR target
    fixed_target = float(candidate.get("intraday_target", price * 1.02))
    target = max(atr_target, fixed_target)
    
    # Use the more conservative of the fixed vs ATR stop
    fixed_stop = float(candidate.get("stop_loss_price", price * 0.985))
    stop = min(atr_stop, fixed_stop)
    
    # Final Sanity: Min 1% target floor
    target = max(target, price * 1.01)
    
    costs = estimate_total_costs(price, target, qty)
    
    # Win probability from AI Score (6.0 → 50%, 9.0 → 80%)
    ai_score = float(candidate.get("ai_score", 6.5))
    win_prob  = max(0.3, min(0.9, 0.5 + (ai_score - 6.0) * 0.1))
    loss_prob = 1.0 - win_prob
    
    gross_profit = (target - price) * qty
    gross_loss   = (price - stop) * qty
    
    # Net EV formula
    net_ev = (win_prob * gross_profit) - (loss_prob * gross_loss) - costs["total"]
    
    return {
        "net_ev": round(net_ev, 2),
        "costs": costs,
        "win_prob": round(win_prob, 2),
        "is_viable": net_ev > 0  # Only trade if mathematically profitable after all costs
    }
