"""
MCP Server: Stock Data
Provides tools for fetching stock prices, OHLCV history, market overview.
"""

import yfinance as yf
import pandas as pd
from stock_lists import NIFTY_50, SP500_TOP50, INDICES, UNIVERSES, get_display_name


def get_stock_price(ticker: str) -> dict:
    """Fetch current stock price, change%, volume."""
    try:
        stock = yf.Ticker(ticker)
        info = stock.info
        price = info.get("currentPrice") or info.get("regularMarketPrice", 0)
        prev_close = info.get("previousClose") or info.get("regularMarketPreviousClose", 0)
        change = ((price - prev_close) / prev_close * 100) if prev_close else 0
        return {
            "ticker": ticker,
            "name": info.get("shortName", get_display_name(ticker)),
            "price": round(price, 2),
            "change_pct": round(change, 2),
            "volume": info.get("volume", 0),
            "day_high": info.get("dayHigh", 0),
            "day_low": info.get("dayLow", 0),
            "prev_close": round(prev_close, 2),
            "market_cap": info.get("marketCap", 0),
            "sector": info.get("sector", "N/A"),
            "fifty_two_week_high": info.get("fiftyTwoWeekHigh", 0),
            "fifty_two_week_low": info.get("fiftyTwoWeekLow", 0),
        }
    except Exception as e:
        return {"ticker": ticker, "error": str(e), "price": 0, "change_pct": 0}


def get_stock_history(ticker: str, interval: str = "1d", period: str = "3mo") -> list[dict]:
    """Fetch OHLCV history as list of dicts for charting."""
    try:
        df = yf.download(ticker, interval=interval, period=period, progress=False)
        if df.empty:
            return []

        # Handle multi-level columns from yfinance
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)

        records = []
        for idx, row in df.iterrows():
            ts = idx
            if hasattr(ts, "timestamp"):
                time_val = int(ts.timestamp())
            else:
                time_val = int(pd.Timestamp(ts).timestamp())

            records.append({
                "time": time_val,
                "open": round(float(row["Open"]), 2),
                "high": round(float(row["High"]), 2),
                "low": round(float(row["Low"]), 2),
                "close": round(float(row["Close"]), 2),
                "volume": int(row.get("Volume", 0)),
            })
        return records
    except Exception as e:
        return []


def get_stock_history_df(ticker: str, interval: str = "1d", period: str = "3mo") -> pd.DataFrame:
    """Fetch OHLCV as DataFrame (for indicator calculations)."""
    try:
        df = yf.download(ticker, interval=interval, period=period, progress=False)
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        return df
    except Exception:
        return pd.DataFrame()


def get_market_overview() -> dict:
    """Get index values for Nifty 50, S&P 500, Bank Nifty, Sensex."""
    result = {}
    for name, symbol in INDICES.items():
        try:
            ticker = yf.Ticker(symbol)
            hist = ticker.history(period="2d")
            if len(hist) >= 2:
                current = float(hist["Close"].iloc[-1])
                prev = float(hist["Close"].iloc[-2])
                change = ((current - prev) / prev * 100)
                result[name] = {
                    "value": round(current, 2),
                    "change_pct": round(change, 2),
                }
            elif len(hist) == 1:
                result[name] = {
                    "value": round(float(hist["Close"].iloc[-1]), 2),
                    "change_pct": 0,
                }
        except Exception:
            result[name] = {"value": 0, "change_pct": 0}
    return result


def get_top_movers(universe: str = "Nifty 50", count: int = 10) -> dict:
    """Get top gainers and losers from a universe."""
    symbols = UNIVERSES.get(universe, NIFTY_50)

    movers = []
    for sym in symbols:
        try:
            ticker = yf.Ticker(sym)
            hist = ticker.history(period="2d")
            if len(hist) >= 2:
                current = float(hist["Close"].iloc[-1])
                prev = float(hist["Close"].iloc[-2])
                change = ((current - prev) / prev * 100)
                movers.append({
                    "symbol": sym,
                    "name": get_display_name(sym),
                    "price": round(current, 2),
                    "change_pct": round(change, 2),
                })
        except Exception:
            continue

    movers.sort(key=lambda x: x["change_pct"], reverse=True)
    return {
        "gainers": movers[:count],
        "losers": movers[-count:][::-1],
    }


def search_stock(query: str) -> list[dict]:
    """Simple symbol search — matches against known lists."""
    query = query.upper()
    results = []
    all_symbols = NIFTY_50 + SP500_TOP50

    for sym in all_symbols:
        display = get_display_name(sym)
        if query in sym.upper() or query in display.upper():
            results.append({"symbol": sym, "name": display})
        if len(results) >= 10:
            break
    return results
