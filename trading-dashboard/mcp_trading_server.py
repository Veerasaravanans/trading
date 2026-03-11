"""
VEERA'S TRADING COMMAND CENTER — MCP Server for Claude Code
Exposes all trading tools via the Model Context Protocol (stdio transport).

Usage:
  claude mcp add --transport stdio veera-trading -- python mcp_trading_server.py
"""

import sys
import os
import json
import logging

# Setup logging to stderr (stdout is reserved for MCP JSON-RPC)
logging.basicConfig(stream=sys.stderr, level=logging.INFO,
                    format="[%(levelname)s] %(message)s")
logger = logging.getLogger("veera-trading")

# Add trading-dashboard to path so imports work
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

from mcp.server.fastmcp import FastMCP
from mcp_servers.stock_data_server import (
    get_stock_price as _get_stock_price,
    get_stock_history as _get_stock_history,
    get_market_overview as _get_market_overview,
    get_top_movers as _get_top_movers,
    search_stock as _search_stock,
)
from mcp_servers.indicator_server import (
    run_indicator as _run_indicator,
    scan_universe as _scan_universe,
)
from mcp_servers.news_server import (
    get_stock_news as _get_stock_news,
    get_stock_info as _get_stock_info,
    get_market_news as _get_market_news,
)
from config import WATCHLIST_FILE

# ---------- MCP Server ----------
mcp = FastMCP("veera-trading")

WATCHLIST_PATH = os.path.join(BASE_DIR, "data", "watchlist.json")


def _load_watchlist() -> list[str]:
    try:
        with open(WATCHLIST_PATH, "r") as f:
            return json.load(f)
    except Exception:
        return []


def _save_watchlist(symbols: list[str]):
    os.makedirs(os.path.dirname(WATCHLIST_PATH), exist_ok=True)
    with open(WATCHLIST_PATH, "w") as f:
        json.dump(symbols, f, indent=2)


def _fmt_number(n, prefix="", suffix=""):
    """Format large numbers for readability."""
    if n is None or n == 0:
        return "N/A"
    if isinstance(n, float) and n != n:  # NaN
        return "N/A"
    if abs(n) >= 1e12:
        return f"{prefix}{n/1e12:.2f}T{suffix}"
    if abs(n) >= 1e9:
        return f"{prefix}{n/1e9:.2f}B{suffix}"
    if abs(n) >= 1e7:
        return f"{prefix}{n/1e7:.2f}Cr{suffix}"
    if abs(n) >= 1e5:
        return f"{prefix}{n/1e5:.2f}L{suffix}"
    return f"{prefix}{n:,.2f}{suffix}"


def _change_emoji(pct):
    if pct > 0:
        return f"+{pct:.2f}%"
    elif pct < 0:
        return f"{pct:.2f}%"
    return "0.00%"


# ==================== TOOLS ====================


@mcp.tool()
def get_stock_price(ticker: str) -> str:
    """Get current stock price, change%, volume, and key fundamentals for any stock.

    Args:
        ticker: Stock symbol (e.g. RELIANCE.NS for Indian stocks, AAPL for US stocks)
    """
    logger.info(f"Getting price for {ticker}")
    data = _get_stock_price(ticker)

    if "error" in data and data.get("price", 0) == 0:
        return f"Error fetching {ticker}: {data['error']}"

    lines = [
        f"**{data.get('name', ticker)}** ({ticker})",
        f"Price: {data['price']:.2f}  |  Change: {_change_emoji(data['change_pct'])}",
        f"Day Range: {data.get('day_low', 0):.2f} — {data.get('day_high', 0):.2f}",
        f"Prev Close: {data.get('prev_close', 0):.2f}",
        f"Volume: {_fmt_number(data.get('volume', 0))}",
        f"Market Cap: {_fmt_number(data.get('market_cap', 0))}",
        f"Sector: {data.get('sector', 'N/A')}",
        f"52W Range: {data.get('fifty_two_week_low', 0):.2f} — {data.get('fifty_two_week_high', 0):.2f}",
    ]
    return "\n".join(lines)


@mcp.tool()
def get_stock_info(ticker: str) -> str:
    """Get detailed company information — sector, industry, PE ratio, EPS, dividend yield, and description.

    Args:
        ticker: Stock symbol (e.g. RELIANCE.NS, AAPL, TCS.NS)
    """
    logger.info(f"Getting info for {ticker}")
    data = _get_stock_info(ticker)

    if "error" in data:
        return f"Error fetching info for {ticker}: {data['error']}"

    lines = [
        f"**{data.get('name', ticker)}** ({ticker})",
        f"Sector: {data.get('sector', 'N/A')}  |  Industry: {data.get('industry', 'N/A')}",
        f"Market Cap: {_fmt_number(data.get('market_cap', 0))}",
        f"P/E Ratio: {data.get('pe_ratio', 0) or 'N/A'}",
        f"EPS: {data.get('eps', 0) or 'N/A'}",
        f"Dividend Yield: {(data.get('dividend_yield', 0) or 0) * 100:.2f}%",
        f"52W Range: {data.get('fifty_two_week_low', 0):.2f} — {data.get('fifty_two_week_high', 0):.2f}",
        f"Avg Volume: {_fmt_number(data.get('avg_volume', 0))}",
        "",
        data.get("description", "No description available."),
    ]
    return "\n".join(lines)


@mcp.tool()
def get_stock_news(ticker: str, count: int = 5) -> str:
    """Get recent news headlines for a stock.

    Args:
        ticker: Stock symbol (e.g. RELIANCE.NS, AAPL)
        count: Number of news items to fetch (default 5)
    """
    logger.info(f"Getting news for {ticker}")
    news = _get_stock_news(ticker, count)

    if not news:
        return f"No recent news found for {ticker}."

    lines = [f"**Recent News for {ticker}:**", ""]
    for i, item in enumerate(news, 1):
        lines.append(f"{i}. **{item['title']}**")
        if item.get("publisher"):
            lines.append(f"   Publisher: {item['publisher']}")
        if item.get("published"):
            lines.append(f"   Date: {item['published']}")
        if item.get("link"):
            lines.append(f"   Link: {item['link']}")
        lines.append("")
    return "\n".join(lines)


@mcp.tool()
def get_market_news() -> str:
    """Get general market news from India (Nifty 50) and US (S&P 500) markets."""
    logger.info("Getting market news")
    news = _get_market_news()

    if not news:
        return "No market news available at the moment."

    lines = ["**Market News:**", ""]
    for i, item in enumerate(news, 1):
        lines.append(f"{i}. **{item['title']}**")
        if item.get("publisher"):
            lines.append(f"   Publisher: {item['publisher']}")
        if item.get("link"):
            lines.append(f"   Link: {item['link']}")
        lines.append("")
    return "\n".join(lines)


@mcp.tool()
def get_market_overview() -> str:
    """Get current values and changes for major indices: Nifty 50, S&P 500, Bank Nifty, Sensex."""
    logger.info("Getting market overview")
    data = _get_market_overview()

    if not data:
        return "Could not fetch market data."

    lines = ["**Market Overview:**", ""]
    for name, info in data.items():
        val = info.get("value", 0)
        chg = info.get("change_pct", 0)
        lines.append(f"  {name}: {val:,.2f}  ({_change_emoji(chg)})")
    return "\n".join(lines)


@mcp.tool()
def get_top_movers(universe: str = "Nifty 50", count: int = 10) -> str:
    """Get today's top gaining and losing stocks in a universe.

    Args:
        universe: Stock universe to scan — "Nifty 50" or "S&P 500 Top 50"
        count: Number of gainers/losers to show (default 10)
    """
    logger.info(f"Getting top movers for {universe}")
    data = _get_top_movers(universe, count)

    lines = [f"**Top Movers — {universe}:**", ""]

    lines.append("GAINERS:")
    for i, s in enumerate(data.get("gainers", []), 1):
        lines.append(f"  {i}. {s['name']} ({s['symbol']}) — {s['price']:.2f}  {_change_emoji(s['change_pct'])}")

    lines.append("")
    lines.append("LOSERS:")
    for i, s in enumerate(data.get("losers", []), 1):
        lines.append(f"  {i}. {s['name']} ({s['symbol']}) — {s['price']:.2f}  {_change_emoji(s['change_pct'])}")

    return "\n".join(lines)


@mcp.tool()
def run_indicator(ticker: str, interval: str = "1d", period: str = "3mo") -> str:
    """Run VEERA'S INDICATOR V3 on a stock — shows Hull MA trend, MACD, and all confluence filter results with BUY/SELL signals.

    Args:
        ticker: Stock symbol (e.g. RELIANCE.NS, AAPL, INFY.NS)
        interval: Timeframe — "5m", "15m", "1h", "1d" (default "1d")
        period: Data period — "1mo", "3mo", "6mo", "1y" (default "3mo")
    """
    logger.info(f"Running indicator on {ticker} ({interval}, {period})")
    data = _run_indicator(ticker, interval, period)

    if "error" in data:
        return f"Error: {data['error']}"

    lines = [f"**VEERA'S INDICATOR V3 — {ticker} ({interval})**", ""]

    # Signal points
    signals = data.get("signal_points", [])
    if signals:
        lines.append(f"Found {len(signals)} signal(s):")
        # Show last 10 signals
        for sp in signals[-10:]:
            strength = sp["score"] / sp["enabled"] if sp["enabled"] > 0 else 0
            strong_tag = " [STRONG]" if strength >= 0.8 else ""
            lines.append(
                f"  {sp['type']}{strong_tag} at {sp.get('time', '?')} — "
                f"Score: {sp['score']}/{sp['enabled']} ({strength*100:.0f}%)"
            )
        if len(signals) > 10:
            lines.append(f"  ... and {len(signals) - 10} earlier signals")
    else:
        lines.append("No active signals found in this period.")

    # Filter status
    lines.append("")
    lines.append("**Filter Dashboard:**")
    filters = data.get("filter_status", {})
    enabled = data.get("enabled_count", 0)
    for fname, status in filters.items():
        state = "ON" if status.get("enabled") else "OFF"
        if status.get("enabled"):
            result = "PASS" if status.get("value") else "FAIL"
            lines.append(f"  {fname}: [{state}] {result}")
        else:
            lines.append(f"  {fname}: [{state}]")
    lines.append(f"  Enabled filters: {enabled}")

    return "\n".join(lines)


@mcp.tool()
def scan_universe(universe: str = "Nifty 50", interval: str = "1d", period: str = "3mo") -> str:
    """Scan all stocks in a universe for active BUY/SELL signals using VEERA'S INDICATOR V3.

    Args:
        universe: Stock universe — "Nifty 50" or "S&P 500 Top 50"
        interval: Timeframe — "5m", "15m", "1h", "1d" (default "1d")
        period: Data period — "1mo", "3mo", "6mo", "1y" (default "3mo")
    """
    logger.info(f"Scanning {universe} ({interval})")
    results = _scan_universe(universe, interval, period)

    if not results:
        return f"No active signals found in {universe} on {interval} timeframe."

    lines = [f"**Scan Results — {universe} ({interval}):**", ""]
    lines.append(f"Found {len(results)} stock(s) with active signals:", )
    lines.append("")

    buys = [r for r in results if r["signal"] == "BUY"]
    sells = [r for r in results if r["signal"] == "SELL"]

    if buys:
        lines.append("BUY SIGNALS:")
        for r in buys:
            strength = r["score"] / r["enabled"] if r["enabled"] > 0 else 0
            strong = " [STRONG]" if strength >= 0.8 else ""
            lines.append(
                f"  {r['name']} ({r['symbol']}) — Price: {r['price']:.2f}  "
                f"Change: {_change_emoji(r['change_pct'])}  "
                f"Score: {r['score']}/{r['enabled']}{strong}"
            )
        lines.append("")

    if sells:
        lines.append("SELL SIGNALS:")
        for r in sells:
            strength = r["score"] / r["enabled"] if r["enabled"] > 0 else 0
            strong = " [STRONG]" if strength >= 0.8 else ""
            lines.append(
                f"  {r['name']} ({r['symbol']}) — Price: {r['price']:.2f}  "
                f"Change: {_change_emoji(r['change_pct'])}  "
                f"Score: {r['score']}/{r['enabled']}{strong}"
            )

    return "\n".join(lines)


@mcp.tool()
def search_stock(query: str) -> str:
    """Search for a stock symbol by name or ticker.

    Args:
        query: Search text (e.g. "RELIANCE", "AAPL", "TCS")
    """
    logger.info(f"Searching for '{query}'")
    results = _search_stock(query)

    if not results:
        return f"No stocks found matching '{query}'. Try Indian stocks with .NS suffix (e.g. RELIANCE.NS) or US stocks without suffix (e.g. AAPL)."

    lines = [f"**Search results for '{query}':**", ""]
    for r in results:
        lines.append(f"  {r['name']} — {r['symbol']}")
    return "\n".join(lines)


@mcp.tool()
def get_watchlist() -> str:
    """Show the current watchlist with live prices and changes."""
    logger.info("Loading watchlist")
    symbols = _load_watchlist()

    if not symbols:
        return "Watchlist is empty. Use manage_watchlist to add stocks."

    lines = ["**Your Watchlist:**", ""]
    for sym in symbols:
        data = _get_stock_price(sym)
        if data.get("price", 0) > 0:
            lines.append(
                f"  {data.get('name', sym)} ({sym}) — "
                f"{data['price']:.2f}  {_change_emoji(data.get('change_pct', 0))}"
            )
        else:
            lines.append(f"  {sym} — Price unavailable")
    return "\n".join(lines)


@mcp.tool()
def manage_watchlist(action: str, symbol: str) -> str:
    """Add or remove a stock from your watchlist.

    Args:
        action: "add" or "remove"
        symbol: Stock symbol to add/remove (e.g. RELIANCE.NS, AAPL)
    """
    logger.info(f"Watchlist {action}: {symbol}")
    symbols = _load_watchlist()
    symbol = symbol.upper()

    if action.lower() == "add":
        if symbol in symbols:
            return f"{symbol} is already in your watchlist."
        symbols.append(symbol)
        _save_watchlist(symbols)
        return f"Added {symbol} to watchlist. Current watchlist: {', '.join(symbols)}"

    elif action.lower() == "remove":
        if symbol not in symbols:
            return f"{symbol} is not in your watchlist. Current: {', '.join(symbols)}"
        symbols.remove(symbol)
        _save_watchlist(symbols)
        return f"Removed {symbol} from watchlist. Current watchlist: {', '.join(symbols)}"

    else:
        return f"Invalid action '{action}'. Use 'add' or 'remove'."


# ==================== MAIN ====================

if __name__ == "__main__":
    logger.info("Starting VEERA'S TRADING MCP Server...")
    mcp.run(transport="stdio")
