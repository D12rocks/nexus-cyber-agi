#!/usr/bin/env python3
"""
Comprehensive Backtester: Technical Indicator Combinations on NSE Stocks
Tests which indicator combo gives 90%+ probability of intraday positive (close > open).
"""

import yfinance as yf
import pandas as pd
import numpy as np
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
import warnings
import sys
import time
import json
import os

warnings.filterwarnings("ignore")

# ─────────────────────────── CONFIG ───────────────────────────
NUM_STOCKS = 60          # Sample size from NIFTY 500
LOOKBACK_DAYS = 400      # Extra days for indicator warmup
DATA_PERIOD = "2y"       # yfinance period
MIN_MCAP_CR = 2000       # Minimum market cap in crores
MAX_WORKERS = 3          # Parallel threads (low to avoid rate limits)
CACHE_DIR = "/Users/dhruvarora/upstox_algo/.yf_cache"

# ─────────────────────────── NIFTY 500 REPRESENTATIVE SAMPLE ───────────────────────────
# Curated list across sectors: IT, Banking, Pharma, Auto, FMCG, Energy, Metals, Infra, etc.
NIFTY500_SAMPLE = [
    # Large-cap IT
    "TCS.NS", "INFY.NS", "WIPRO.NS", "HCLTECH.NS", "TECHM.NS", "LTIM.NS",
    # Banking
    "HDFCBANK.NS", "ICICIBANK.NS", "SBIN.NS", "KOTAKBANK.NS", "AXISBANK.NS",
    "BANKBARODA.NS", "PNB.NS", "INDUSINDBK.NS", "FEDERALBNK.NS",
    # Pharma
    "SUNPHARMA.NS", "DRREDDY.NS", "CIPLA.NS", "DIVISLAB.NS", "AUROPHARMA.NS",
    # Auto
    "MARUTI.NS", "TATAMOTORS.NS", "M&M.NS", "BAJAJ-AUTO.NS", "HEROMOTOCO.NS",
    "EICHERMOT.NS", "ASHOKLEY.NS",
    # FMCG
    "HINDUNILVR.NS", "ITC.NS", "NESTLEIND.NS", "BRITANNIA.NS", "DABUR.NS",
    "MARICO.NS", "COLPAL.NS",
    # Energy / Oil
    "RELIANCE.NS", "ONGC.NS", "BPCL.NS", "IOC.NS", "NTPC.NS", "POWERGRID.NS",
    "TATAPOWER.NS", "ADANIENT.NS",
    # Metals / Mining
    "TATASTEEL.NS", "HINDALCO.NS", "JSWSTEEL.NS", "VEDL.NS", "COALINDIA.NS",
    # Infra / Capital Goods
    "LT.NS", "ULTRACEMCO.NS", "GRASIM.NS", "AMBUJACEM.NS", "ACC.NS",
    # Telecom / Media
    "BHARTIARTL.NS", "IDEA.NS",
    # Insurance / Financial Services
    "SBILIFE.NS", "HDFCLIFE.NS", "BAJFINANCE.NS", "BAJAJFINSV.NS",
    "MUTHOOTFIN.NS",
    # Chemicals / Specialty
    "PIDILITIND.NS", "SRF.NS", "ATUL.NS",
    # Diversified
    "TITAN.NS", "TRENT.NS", "ZOMATO.NS", "DMART.NS", "IRCTC.NS",
    "HAL.NS", "BEL.NS", "DIXON.NS", "APOLLOHOSP.NS", "MAXHEALTH.NS",
]


# ─────────────────────────── TECHNICAL INDICATORS ───────────────────────────
def compute_rsi(close, period=14):
    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1/period, min_periods=period).mean()
    avg_loss = loss.ewm(alpha=1/period, min_periods=period).mean()
    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))


def compute_macd(close, fast=12, slow=26, signal=9):
    ema_fast = close.ewm(span=fast, adjust=False).mean()
    ema_slow = close.ewm(span=slow, adjust=False).mean()
    macd_line = ema_fast - ema_slow
    signal_line = macd_line.ewm(span=signal, adjust=False).mean()
    histogram = macd_line - signal_line
    return macd_line, signal_line, histogram


def compute_supertrend(df, period=7, multiplier=3):
    hl2 = (df["High"] + df["Low"]) / 2
    atr = compute_atr(df, period)
    upper_band = hl2 + multiplier * atr
    lower_band = hl2 - multiplier * atr

    supertrend = pd.Series(index=df.index, dtype=float)
    direction = pd.Series(index=df.index, dtype=float)

    supertrend.iloc[0] = upper_band.iloc[0]
    direction.iloc[0] = -1

    for i in range(1, len(df)):
        if df["Close"].iloc[i] > upper_band.iloc[i - 1]:
            direction.iloc[i] = 1
        elif df["Close"].iloc[i] < lower_band.iloc[i - 1]:
            direction.iloc[i] = -1
        else:
            direction.iloc[i] = direction.iloc[i - 1]
            if direction.iloc[i] == 1 and lower_band.iloc[i] < lower_band.iloc[i - 1]:
                lower_band.iloc[i] = lower_band.iloc[i - 1]
            if direction.iloc[i] == -1 and upper_band.iloc[i] > upper_band.iloc[i - 1]:
                upper_band.iloc[i] = upper_band.iloc[i - 1]

        supertrend.iloc[i] = lower_band.iloc[i] if direction.iloc[i] == 1 else upper_band.iloc[i]

    return supertrend, direction


def compute_atr(df, period=14):
    high_low = df["High"] - df["Low"]
    high_close = (df["High"] - df["Close"].shift(1)).abs()
    low_close = (df["Low"] - df["Close"].shift(1)).abs()
    true_range = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
    return true_range.ewm(span=period, adjust=False).mean()


def compute_adx(df, period=14):
    plus_dm = df["High"].diff()
    minus_dm = -df["Low"].diff()
    plus_dm = plus_dm.where((plus_dm > minus_dm) & (plus_dm > 0), 0)
    minus_dm = minus_dm.where((minus_dm > plus_dm) & (minus_dm > 0), 0)

    atr = compute_atr(df, period)
    plus_di = 100 * (plus_dm.ewm(span=period, adjust=False).mean() / atr)
    minus_di = 100 * (minus_dm.ewm(span=period, adjust=False).mean() / atr)
    dx = 100 * ((plus_di - minus_di).abs() / (plus_di + minus_di))
    adx = dx.ewm(span=period, adjust=False).mean()
    return adx, plus_di, minus_di


def compute_bollinger(close, period=20, std_dev=2):
    sma = close.rolling(period).mean()
    std = close.rolling(period).std()
    upper = sma + std_dev * std
    lower = sma - std_dev * std
    bandwidth = (upper - lower) / sma
    return upper, lower, sma, bandwidth


def compute_vwap(df):
    """Intraday VWAP proxy using cumulative typical price * volume."""
    typical = (df["High"] + df["Low"] + df["Close"]) / 3
    cum_tp_vol = (typical * df["Volume"]).rolling(20).sum()
    cum_vol = df["Volume"].rolling(20).sum()
    return cum_tp_vol / cum_vol


def compute_obv(df):
    obv = pd.Series(0, index=df.index, dtype=float)
    for i in range(1, len(df)):
        if df["Close"].iloc[i] > df["Close"].iloc[i - 1]:
            obv.iloc[i] = obv.iloc[i - 1] + df["Volume"].iloc[i]
        elif df["Close"].iloc[i] < df["Close"].iloc[i - 1]:
            obv.iloc[i] = obv.iloc[i - 1] - df["Volume"].iloc[i]
        else:
            obv.iloc[i] = obv.iloc[i - 1]
    return obv


def compute_mfi(df, period=14):
    typical = (df["High"] + df["Low"] + df["Close"]) / 3
    raw_money = typical * df["Volume"]
    pos_flow = pd.Series(0.0, index=df.index)
    neg_flow = pd.Series(0.0, index=df.index)
    for i in range(1, len(df)):
        if typical.iloc[i] > typical.iloc[i - 1]:
            pos_flow.iloc[i] = raw_money.iloc[i]
        else:
            neg_flow.iloc[i] = raw_money.iloc[i]
    pos_sum = pos_flow.rolling(period).sum()
    neg_sum = neg_flow.rolling(period).sum()
    mfi = 100 - (100 / (1 + pos_sum / neg_sum.replace(0, 1e-10)))
    return mfi


def compute_stochastic(df, k_period=14, d_period=3):
    low_min = df["Low"].rolling(k_period).min()
    high_max = df["High"].rolling(k_period).max()
    k = 100 * (df["Close"] - low_min) / (high_max - low_min + 1e-10)
    d = k.rolling(d_period).mean()
    return k, d


def compute_hma(close, period=9):
    half_wma = close.rolling(period // 2).mean()
    full_wma = close.rolling(period).mean()
    diff = 2 * half_wma - full_wma
    hma = diff.rolling(int(np.sqrt(period))).mean()
    return hma


# ─────────────────────────── COMPUTE ALL SIGNALS ───────────────────────────
def compute_all_indicators(df):
    """Add all technical indicator columns to the dataframe."""
    if len(df) < 60:
        return None

    close = df["Close"]
    high = df["High"]
    low = df["Low"]
    volume = df["Volume"]
    open_ = df["Open"]

    # RSI
    df["rsi"] = compute_rsi(close, 14)

    # MACD
    macd_line, signal_line, histogram = compute_macd(close)
    df["macd"] = macd_line
    df["macd_signal"] = signal_line
    df["macd_hist"] = histogram
    df["macd_bullish_cross"] = (
        (df["macd_hist"] > 0) & (df["macd_hist"].shift(1) <= 0)
    )

    # SuperTrend
    _, direction = compute_supertrend(df)
    df["supertrend_up"] = direction == 1

    # ADX
    adx, plus_di, minus_di = compute_adx(df)
    df["adx"] = adx
    df["plus_di"] = plus_di
    df["minus_di"] = minus_di

    # Bollinger Bands
    bb_upper, bb_lower, bb_mid, bb_bw = compute_bollinger(close)
    df["bb_upper"] = bb_upper
    df["bb_lower"] = bb_lower
    df["bb_mid"] = bb_mid
    df["bb_bandwidth"] = bb_bw
    # Squeeze: bandwidth in lowest 20% of its 120-day range
    bw_min = bb_bw.rolling(120).min()
    bw_max = bb_bw.rolling(120).max()
    bw_pct = (bb_bw - bw_min) / (bw_max - bw_min + 1e-10)
    df["bb_squeeze"] = bw_pct < 0.2
    # Breakout: price breaks above upper band after squeeze
    df["bb_squeeze_breakout"] = (
        df["bb_squeeze"].shift(1).fillna(False) & (close > bb_upper)
    )

    # VWAP
    df["vwap"] = compute_vwap(df)
    df["price_above_vwap"] = close > df["vwap"]

    # OBV
    df["obv"] = compute_obv(df)
    df["obv_slope5"] = df["obv"].diff(5)
    df["obv_bullish"] = df["obv_slope5"] > 0

    # Volume surge
    vol_2d = volume.rolling(2).mean()
    vol_20d = volume.rolling(20).mean()
    df["vol_surge"] = vol_2d / vol_20d.replace(0, 1)

    # MFI
    df["mfi"] = compute_mfi(df)

    # Stochastic
    k, d = compute_stochastic(df)
    df["stoch_k"] = k
    df["stoch_d"] = d
    df["stoch_bullish_cross"] = (
        (k > d) & (k.shift(1) <= d.shift(1)) & (k.shift(1) < 30)
    )

    # HMA
    df["hma"] = compute_hma(close)
    df["hma_bullish"] = close > df["hma"]

    # SMA 20
    df["sma20"] = close.rolling(20).mean()
    df["price_above_sma20"] = close > df["sma20"]

    # EMA 9 vs 21
    df["ema9"] = close.ewm(span=9, adjust=False).mean()
    df["ema21"] = close.ewm(span=21, adjust=False).mean()
    df["ema9_above_ema21"] = df["ema9"] > df["ema21"]

    # Consecutive green candles
    green = (close > open_).astype(int)
    consec = pd.Series(0, index=df.index)
    for i in range(1, len(df)):
        if green.iloc[i] == 1:
            consec.iloc[i] = consec.iloc[i - 1] + 1
        else:
            consec.iloc[i] = 0
    df["consec_green"] = consec

    # ATR%
    atr = compute_atr(df, 14)
    df["atr_pct"] = atr / close * 100

    # Previous candle body size
    df["prev_body_pct"] = ((close.shift(1) - open_.shift(1)).abs() / open_.shift(1) * 100)
    df["prev_conviction"] = df["prev_body_pct"] > 0.5

    # Gap up open
    df["gap_up"] = (open_ - close.shift(1)) / close.shift(1) * 100 > 0.3

    # Price within 5% of 52-week high
    high_52w = high.rolling(252, min_periods=200).max()
    df["near_52w_high"] = close >= high_52w * 0.95

    # Intraday result: close > open
    df["intraday_positive"] = close > open_
    df["intraday_return"] = (close - open_) / open_ * 100

    return df


# ─────────────────────────── FETCH DATA ───────────────────────────
def _clean_df(df):
    """Clean a yfinance dataframe: reset index, normalize Date, strip tz."""
    df = df.reset_index()
    if "Date" in df.columns:
        df["Date"] = pd.to_datetime(df["Date"], utc=True).dt.tz_localize(None)
    elif "Datetime" in df.columns:
        df.rename(columns={"Datetime": "Date"}, inplace=True)
        df["Date"] = pd.to_datetime(df["Date"], utc=True).dt.tz_localize(None)
    return df


def fetch_stock_data(symbol):
    """Fetch 2 years of data for a stock, return (symbol, df) or None."""
    cache_file = os.path.join(CACHE_DIR, f"{symbol.replace('.', '_')}.pkl")
    if os.path.exists(cache_file):
        try:
            df = pd.read_pickle(cache_file)
            if len(df) > 100:
                return (symbol, df)
        except Exception:
            pass

    for attempt in range(3):
        try:
            time.sleep(0.5 + attempt * 1)  # rate limit backoff
            ticker = yf.Ticker(symbol)
            df = ticker.history(period=DATA_PERIOD, interval="1d")
            if df is None or len(df) < 100:
                return None
            df = _clean_df(df)
            df.to_pickle(cache_file)
            return (symbol, df)
        except Exception as e:
            if attempt == 2:
                return None
            time.sleep(2)
    return None


def fetch_nifty_data():
    """Fetch NIFTY 50 index for relative strength calc."""
    cache_file = os.path.join(CACHE_DIR, "NIFTY50.pkl")
    if os.path.exists(cache_file):
        try:
            df = pd.read_pickle(cache_file)
            if len(df) > 100:
                return df
        except Exception:
            pass
    for attempt in range(3):
        try:
            time.sleep(1)
            df = yf.Ticker("^NSEI").history(period=DATA_PERIOD, interval="1d")
            if df is not None and len(df) > 100:
                df = _clean_df(df)
                df.to_pickle(cache_file)
                return df
        except Exception:
            time.sleep(2)
    return None


# ─────────────────────────── FILTER DEFINITIONS ───────────────────────────
INDIVIDUAL_FILTERS = {
    "Volume>2x": lambda df: df["vol_surge"] > 2,
    "RSI 40-65": lambda df: (df["rsi"] >= 40) & (df["rsi"] <= 65),
    "MACD Bullish Cross": lambda df: df["macd_bullish_cross"],
    "SuperTrend UP": lambda df: df["supertrend_up"],
    "ADX>25 +DI>-DI": lambda df: (df["adx"] > 25) & (df["plus_di"] > df["minus_di"]),
    "Price>VWAP": lambda df: df["price_above_vwap"],
    "OBV Bullish": lambda df: df["obv_bullish"],
    "BB Squeeze Breakout": lambda df: df["bb_squeeze_breakout"],
    "Stoch Bullish Cross": lambda df: df["stoch_bullish_cross"],
    "MFI<70": lambda df: df["mfi"] < 70,
    "Price>SMA20": lambda df: df["price_above_sma20"],
    "EMA9>EMA21": lambda df: df["ema9_above_ema21"],
    "Gap Up Open": lambda df: df["gap_up"],
    "Near 52W High": lambda df: df["near_52w_high"],
}

COMBO_DEFINITIONS = {
    "COMBO A: Vol>2x+ST_UP+MACD+RSI40-65": [
        "Volume>2x", "SuperTrend UP", "MACD Bullish Cross", "RSI 40-65"
    ],
    "COMBO B: Vol>2x+ADX>25+VWAP+OBV": [
        "Volume>2x", "ADX>25 +DI>-DI", "Price>VWAP", "OBV Bullish"
    ],
    "COMBO C: Vol>3x+ST_UP+SMA20+RSI<70": None,  # custom
    "COMBO D: BB_Break+Vol>2x+MACD+ADX>25": [
        "BB Squeeze Breakout", "Volume>2x", "MACD Bullish Cross", "ADX>25 +DI>-DI"
    ],
    "COMBO E: Vol>2x+ST+MACD+VWAP+RSI+ADX>20": None,  # custom
    "COMBO F: Vol>3x+ST+EMA9>21+OBV+MFI<70": None,  # custom
    "COMBO G: 7-filter strict": [
        "Volume>2x", "SuperTrend UP", "MACD Bullish Cross", "Price>VWAP",
        "ADX>25 +DI>-DI", "OBV Bullish", "RSI 40-65"
    ],
    "COMBO H: GapUp+Vol>2x+ST+VWAP": [
        "Gap Up Open", "Volume>2x", "SuperTrend UP", "Price>VWAP"
    ],
    "COMBO I: 52WHigh+Vol>2x+ST+ADX>25": [
        "Near 52W High", "Volume>2x", "SuperTrend UP", "ADX>25 +DI>-DI"
    ],
    "COMBO J: Ultra-strict 9-filter": None,  # custom
}

# Custom combo filters
def combo_c_filter(df):
    return (
        (df["vol_surge"] > 3) &
        df["supertrend_up"] &
        df["price_above_sma20"] &
        (df["rsi"] < 70)
    )

def combo_e_filter(df):
    return (
        (df["vol_surge"] > 2) &
        df["supertrend_up"] &
        df["macd_bullish_cross"] &
        df["price_above_vwap"] &
        ((df["rsi"] >= 40) & (df["rsi"] <= 65)) &
        (df["adx"] > 20)
    )

def combo_f_filter(df):
    return (
        (df["vol_surge"] > 3) &
        df["supertrend_up"] &
        df["ema9_above_ema21"] &
        df["obv_bullish"] &
        (df["mfi"] < 70)
    )

def combo_j_filter(df):
    return (
        (df["vol_surge"] > 3) &
        df["supertrend_up"] &
        df["macd_bullish_cross"] &
        df["price_above_vwap"] &
        (df["adx"] > 25) & (df["plus_di"] > df["minus_di"]) &
        df["obv_bullish"] &
        ((df["rsi"] >= 40) & (df["rsi"] <= 65)) &
        (df["mfi"] < 70) &
        df["ema9_above_ema21"]
    )


CUSTOM_COMBOS = {
    "COMBO C: Vol>3x+ST_UP+SMA20+RSI<70": combo_c_filter,
    "COMBO E: Vol>2x+ST+MACD+VWAP+RSI+ADX>20": combo_e_filter,
    "COMBO F: Vol>3x+ST+EMA9>21+OBV+MFI<70": combo_f_filter,
    "COMBO J: Ultra-strict 9-filter": combo_j_filter,
}


# ─────────────────────────── EVALUATE SIGNALS ───────────────────────────
def evaluate_filter(all_stock_data, filter_name, filter_func, start_date):
    """Evaluate a single filter across all stocks. Returns stats dict."""
    total_signals = 0
    wins = 0
    returns_list = []
    vol_surges = []

    for symbol, df in all_stock_data.items():
        mask = df["Date"] >= start_date
        df_year = df[mask].copy()
        if len(df_year) < 20:
            continue

        try:
            signals = filter_func(df_year).fillna(False)
        except Exception:
            continue

        signal_days = df_year[signals]
        if len(signal_days) == 0:
            continue

        total_signals += len(signal_days)
        wins += signal_days["intraday_positive"].sum()
        returns_list.extend(signal_days["intraday_return"].dropna().tolist())
        vol_surges.extend(signal_days["vol_surge"].dropna().tolist())

    if total_signals == 0:
        return None

    # Calculate months in range
    months = 12  # approximately 1 year

    result = {
        "Filter": filter_name,
        "Total Signals": total_signals,
        "Wins": int(wins),
        "Win Rate %": round(wins / total_signals * 100, 2),
        "Avg Return %": round(np.mean(returns_list), 3) if returns_list else 0,
        "Max Drawdown %": round(min(returns_list), 3) if returns_list else 0,
        "Avg Vol Surge": round(np.mean(vol_surges), 2) if vol_surges else 0,
        "Signals/Month": round(total_signals / months, 1),
    }
    return result


def evaluate_combo_from_names(all_stock_data, combo_name, filter_names, start_date):
    """Evaluate a combo that's an AND of named individual filters."""
    def combined_filter(df):
        mask = pd.Series(True, index=df.index)
        for fname in filter_names:
            mask = mask & INDIVIDUAL_FILTERS[fname](df).fillna(False)
        return mask
    return evaluate_filter(all_stock_data, combo_name, combined_filter, start_date)


# ─────────────────────────── PROGRESSIVE COMBOS ───────────────────────────
def build_progressive_combos(individual_results):
    """Sort individual filters by win rate and build progressive combos."""
    sorted_filters = sorted(
        [r for r in individual_results if r is not None],
        key=lambda x: x["Win Rate %"],
        reverse=True
    )

    combos = {}
    for n in range(2, min(9, len(sorted_filters) + 1)):
        top_n_names = [r["Filter"] for r in sorted_filters[:n]]
        combo_name = f"Top-{n}: {' + '.join(top_n_names[:3])}{'...' if n > 3 else ''}"
        combos[combo_name] = top_n_names

    return combos


# ─────────────────────────── MAIN ───────────────────────────
def main():
    start_time = time.time()
    os.makedirs(CACHE_DIR, exist_ok=True)

    print("=" * 80)
    print("  COMPREHENSIVE BACKTEST: Technical Indicator Combinations on NSE Stocks")
    print("  Target: 90%+ Win Rate (Close > Open on Signal Day)")
    print("=" * 80)
    print()

    # 1. Fetch NIFTY index
    print("[1/6] Fetching NIFTY 50 index data...")
    nifty_df = fetch_nifty_data()
    if nifty_df is not None:
        print(f"  NIFTY data: {len(nifty_df)} days")
    else:
        print("  WARNING: Could not fetch NIFTY index data")

    # 2. Fetch stock data in parallel
    print(f"\n[2/6] Fetching data for {len(NIFTY500_SAMPLE)} stocks (parallel)...")
    all_stock_data = {}
    failed = []

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = {executor.submit(fetch_stock_data, sym): sym for sym in NIFTY500_SAMPLE}
        done_count = 0
        for future in as_completed(futures):
            done_count += 1
            result = future.result()
            if result is not None:
                symbol, df = result
                all_stock_data[symbol] = df
            else:
                failed.append(futures[future])
            if done_count % 10 == 0 or done_count == len(futures):
                print(f"  Progress: {done_count}/{len(futures)} fetched, {len(all_stock_data)} valid")

    print(f"  Total stocks with data: {len(all_stock_data)}")
    if failed:
        print(f"  Failed: {len(failed)} stocks")

    if len(all_stock_data) < 20:
        print("ERROR: Not enough stocks with data. Exiting.")
        sys.exit(1)

    # 3. Compute indicators for each stock
    print(f"\n[3/6] Computing technical indicators for {len(all_stock_data)} stocks...")
    processed = {}
    for i, (sym, df) in enumerate(all_stock_data.items()):
        result = compute_all_indicators(df.copy())
        if result is not None:
            processed[sym] = result
        if (i + 1) % 10 == 0:
            print(f"  Indicators computed: {i + 1}/{len(all_stock_data)}")
    print(f"  Stocks with valid indicators: {len(processed)}")

    # Define 1-year lookback start date
    start_date = pd.Timestamp(datetime.now() - timedelta(days=365))
    print(f"  Backtest period: {start_date.date()} to today")

    # 4. Evaluate individual filters
    print(f"\n[4/6] Evaluating {len(INDIVIDUAL_FILTERS)} individual filters...")
    individual_results = []
    for fname, ffunc in INDIVIDUAL_FILTERS.items():
        r = evaluate_filter(processed, fname, ffunc, start_date)
        if r:
            individual_results.append(r)
            print(f"  {fname:30s} -> Win Rate: {r['Win Rate %']:6.2f}% | Signals: {r['Total Signals']:5d} | Signals/Mo: {r['Signals/Month']}")
        else:
            print(f"  {fname:30s} -> No signals")

    # 5. Build progressive combos from top individuals
    print(f"\n[5/6] Evaluating progressive and hypothesized combos...")
    combo_results = []

    # Progressive combos
    prog_combos = build_progressive_combos(individual_results)
    for cname, fnames in prog_combos.items():
        r = evaluate_combo_from_names(processed, cname, fnames, start_date)
        if r:
            combo_results.append(r)
            print(f"  {cname[:50]:50s} -> Win Rate: {r['Win Rate %']:6.2f}% | Signals: {r['Total Signals']:5d}")

    # Named combos (from COMBO_DEFINITIONS)
    for cname, fnames in COMBO_DEFINITIONS.items():
        if cname in CUSTOM_COMBOS:
            r = evaluate_filter(processed, cname, CUSTOM_COMBOS[cname], start_date)
        elif fnames is not None:
            r = evaluate_combo_from_names(processed, cname, fnames, start_date)
        else:
            continue
        if r:
            combo_results.append(r)
            print(f"  {cname[:50]:50s} -> Win Rate: {r['Win Rate %']:6.2f}% | Signals: {r['Total Signals']:5d}")

    # 6. Output results
    print(f"\n[6/6] Compiling results...\n")
    print("=" * 120)
    print("  RESULTS: ALL FILTERS & COMBOS (sorted by Win Rate descending)")
    print("=" * 120)

    all_results = individual_results + combo_results
    all_results.sort(key=lambda x: (-x["Win Rate %"], -x["Signals/Month"]))

    # Print table header
    header = f"{'Rank':<5} {'Filter/Combo':<55} {'Win%':>7} {'Signals':>8} {'Wins':>6} {'AvgRet%':>8} {'MaxDD%':>8} {'AvgVol':>7} {'Sig/Mo':>7}"
    print(header)
    print("-" * 120)

    for i, r in enumerate(all_results, 1):
        row = (
            f"{i:<5} "
            f"{r['Filter'][:54]:<55} "
            f"{r['Win Rate %']:>6.2f}% "
            f"{r['Total Signals']:>7d} "
            f"{r['Wins']:>6d} "
            f"{r['Avg Return %']:>7.3f}% "
            f"{r['Max Drawdown %']:>7.3f}% "
            f"{r['Avg Vol Surge']:>6.2f}x "
            f"{r['Signals/Month']:>6.1f}"
        )
        # Highlight 90%+ win rate
        if r["Win Rate %"] >= 90:
            row = "*** " + row + " ***"
        print(row)

    # Recommendation
    print("\n" + "=" * 120)
    print("  RECOMMENDATION")
    print("=" * 120)

    # Find best combo with 90%+ and 2+ signals/month
    best_90 = [r for r in all_results if r["Win Rate %"] >= 90 and r["Signals/Month"] >= 2]
    if best_90:
        best = best_90[0]
        print(f"\n  BEST COMBO (90%+ win rate, 2+ signals/month):")
        print(f"    Name:         {best['Filter']}")
        print(f"    Win Rate:     {best['Win Rate %']:.2f}%")
        print(f"    Total Signals: {best['Total Signals']} over 1 year")
        print(f"    Signals/Month: {best['Signals/Month']}")
        print(f"    Avg Return:   {best['Avg Return %']:.3f}%")
        print(f"    Max Drawdown: {best['Max Drawdown %']:.3f}%")
    else:
        # Relax to 85%+
        best_85 = [r for r in all_results if r["Win Rate %"] >= 85 and r["Signals/Month"] >= 1]
        if best_85:
            best = best_85[0]
            print(f"\n  No combo achieved 90% with 2+ signals/month.")
            print(f"  BEST ACHIEVABLE (85%+ win rate):")
        else:
            best = all_results[0] if all_results else None
            print(f"\n  No combo achieved 85%+ win rate with sufficient signals.")
            print(f"  HIGHEST WIN RATE COMBO:")

        if best:
            print(f"    Name:         {best['Filter']}")
            print(f"    Win Rate:     {best['Win Rate %']:.2f}%")
            print(f"    Total Signals: {best['Total Signals']} over 1 year")
            print(f"    Signals/Month: {best['Signals/Month']}")
            print(f"    Avg Return:   {best['Avg Return %']:.3f}%")
            print(f"    Max Drawdown: {best['Max Drawdown %']:.3f}%")

    # Show top 5 with best balance of win rate and frequency
    print(f"\n  TOP 5 BALANCED (Win Rate x Frequency):")
    scored = [
        {**r, "score": r["Win Rate %"] * min(r["Signals/Month"], 10)}
        for r in all_results if r["Signals/Month"] >= 1
    ]
    scored.sort(key=lambda x: -x["score"])
    for i, r in enumerate(scored[:5], 1):
        print(f"    {i}. {r['Filter'][:60]:<60} WR={r['Win Rate %']:.1f}% Sig/Mo={r['Signals/Month']:.1f} AvgRet={r['Avg Return %']:.3f}%")

    elapsed = time.time() - start_time
    print(f"\n  Total execution time: {elapsed:.1f} seconds")
    print("=" * 120)


if __name__ == "__main__":
    main()
