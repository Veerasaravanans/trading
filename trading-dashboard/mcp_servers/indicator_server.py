"""
MCP Server: Indicator Engine
Runs VEERA'S INDICATOR V3 on stock data, returns signals and filter scores.
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from indicator import calculate_signals, get_latest_signal
from mcp_servers.stock_data_server import get_stock_history_df, get_stock_history
from stock_lists import UNIVERSES, NIFTY_50
from config import DEFAULT_FILTER_CONFIG
from concurrent.futures import ThreadPoolExecutor, as_completed


def run_indicator(ticker: str, interval: str = "1d", period: str = "3mo",
                  filter_config: dict = None) -> dict:
    """
    Run full indicator analysis on a stock.
    Returns OHLCV + Hull MA + signals + filter status.
    """
    df = get_stock_history_df(ticker, interval, period)
    if df.empty:
        return {"error": f"No data for {ticker}", "ticker": ticker}

    config = filter_config or DEFAULT_FILTER_CONFIG
    result = calculate_signals(df, config)

    # Prepare Hull MA data for charting
    hull_data = []
    hma = result["hull_ma"]
    trend = result["trend_up"]
    for i in range(len(df)):
        if not hasattr(df.index[i], "timestamp"):
            continue
        val = hma.iloc[i]
        if hasattr(val, "item"):
            val = val.item()
        if val != val:  # NaN check
            continue
        hull_data.append({
            "time": int(df.index[i].timestamp()),
            "value": round(float(val), 2),
            "color": "#00C853" if bool(trend.iloc[i]) else "#D50000",
        })

    # OHLCV for chart
    ohlcv = get_stock_history(ticker, interval, period)

    return {
        "ticker": ticker,
        "ohlcv": ohlcv,
        "hull_ma": hull_data,
        "signal_points": result["signal_points"],
        "filter_status": result["filter_status"],
        "enabled_count": result["enabled_count"],
    }


def _scan_single(ticker: str, interval: str, period: str, config: dict) -> dict:
    """Scan a single stock (used in thread pool)."""
    try:
        df = get_stock_history_df(ticker, interval, period)
        if df.empty:
            return None

        sig = get_latest_signal(df, config)
        if sig["signal"] == "NONE":
            return None

        # Get current price info
        last_close = float(df["Close"].iloc[-1])
        prev_close = float(df["Close"].iloc[-2]) if len(df) >= 2 else last_close
        change = ((last_close - prev_close) / prev_close * 100) if prev_close else 0

        return {
            "symbol": ticker,
            "name": ticker.replace(".NS", ""),
            "price": round(last_close, 2),
            "change_pct": round(change, 2),
            "signal": sig["signal"],
            "score": sig["score"],
            "enabled": sig["enabled"],
            "time": sig.get("time", ""),
        }
    except Exception:
        return None


def scan_universe(universe: str = "Nifty 50", interval: str = "1d",
                  period: str = "3mo", filter_config: dict = None) -> list[dict]:
    """
    Scan all stocks in a universe, return those with active signals.
    Uses thread pool for parallel fetching.
    """
    symbols = UNIVERSES.get(universe, NIFTY_50)
    config = filter_config or DEFAULT_FILTER_CONFIG
    results = []

    with ThreadPoolExecutor(max_workers=10) as executor:
        futures = {
            executor.submit(_scan_single, sym, interval, period, config): sym
            for sym in symbols
        }
        for future in as_completed(futures):
            result = future.result()
            if result:
                results.append(result)

    # Sort: BUY signals first (by score desc), then SELL (by score desc)
    results.sort(key=lambda x: (-1 if x["signal"] == "BUY" else 1, -x["score"]))
    return results
