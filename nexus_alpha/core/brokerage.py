"""
NEXUS ALPHA — core/brokerage.py
Exact Upstox MIS intraday charge calculator.
Single source; imported by both researcher and executor.
"""

from core.config import (
    UPSTOX_BROKERAGE_FLAT, UPSTOX_STT_BUY_PCT, UPSTOX_STT_SELL_PCT,
    UPSTOX_SEBI_PCT, UPSTOX_STAMP_PCT, UPSTOX_NSE_TRANS_PCT, UPSTOX_GST_PCT
)


def calculate_charges(buy_price: float, sell_price: float, qty: int) -> dict:
    """
    Returns a breakdown of all Upstox MIS intraday charges.
    Both buy and sell legs included.
    """
    buy_value  = buy_price  * qty
    sell_value = sell_price * qty
    turnover   = buy_value + sell_value

    brokerage  = min(UPSTOX_BROKERAGE_FLAT, buy_value  * 0.0003) \
               + min(UPSTOX_BROKERAGE_FLAT, sell_value * 0.0003)

    stt        = sell_value * UPSTOX_STT_SELL_PCT          # STT only on sell for MIS
    sebi       = turnover   * UPSTOX_SEBI_PCT
    stamp      = buy_value  * UPSTOX_STAMP_PCT
    nse_trans  = turnover   * UPSTOX_NSE_TRANS_PCT
    gst        = (brokerage + sebi) * UPSTOX_GST_PCT

    total      = brokerage + stt + sebi + stamp + nse_trans + gst

    gross_pnl  = (sell_price - buy_price) * qty
    net_pnl    = gross_pnl - total
    breakeven  = buy_price + (total / qty)

    return {
        "buy_value":    round(buy_value,  2),
        "sell_value":   round(sell_value, 2),
        "brokerage":    round(brokerage,  2),
        "stt":          round(stt,        2),
        "sebi":         round(sebi,       4),
        "stamp":        round(stamp,      2),
        "nse_trans":    round(nse_trans,  2),
        "gst":          round(gst,        2),
        "total_charges":round(total,      2),
        "gross_pnl":    round(gross_pnl,  2),
        "net_pnl":      round(net_pnl,    2),
        "breakeven":    round(breakeven,  2),
    }


def estimate_min_move_for_profit(buy_price: float, qty: int) -> float:
    """Minimum price move (₹) required to clear all charges on a round trip."""
    dummy = calculate_charges(buy_price, buy_price, qty)
    return round(dummy["total_charges"] / qty, 4)


def slippage_estimate(price: float, liquidity: str = "normal") -> float:
    """
    Realistic slippage for paper trading simulation.
    liquidity: 'high' (Nifty50), 'normal' (Nifty200), 'low' (small-cap)
    """
    rates = {"high": 0.0003, "normal": 0.0007, "low": 0.0015}
    return price * rates.get(liquidity, 0.0007)
