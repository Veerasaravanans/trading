"""
VEERA'S TRADING CLI — Command-line interface for trading tools.

Usage:
  python cli.py price RELIANCE.NS
  python cli.py scan "Nifty 50"
  python cli.py indicator INFY.NS --interval 15m
  python cli.py news TCS.NS
  python cli.py market
  python cli.py movers
  python cli.py watchlist
  python cli.py add WIPRO.NS
  python cli.py remove WIPRO.NS
  python cli.py chat "analyze RELIANCE.NS"
"""

import sys
import os
import json
import argparse

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from mcp_servers.stock_data_server import (
    get_stock_price, get_market_overview, get_top_movers, search_stock,
)
from mcp_servers.indicator_server import run_indicator, scan_universe
from mcp_servers.news_server import get_stock_news, get_stock_info, get_market_news

WATCHLIST_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "watchlist.json")

# ANSI colors
GREEN = "\033[92m"
RED = "\033[91m"
YELLOW = "\033[93m"
BLUE = "\033[94m"
BOLD = "\033[1m"
DIM = "\033[2m"
RESET = "\033[0m"


def fmt_change(pct):
    if pct > 0:
        return f"{GREEN}+{pct:.2f}%{RESET}"
    elif pct < 0:
        return f"{RED}{pct:.2f}%{RESET}"
    return f"{DIM}0.00%{RESET}"


def fmt_number(n):
    if not n or n == 0:
        return "N/A"
    if abs(n) >= 1e12:
        return f"{n/1e12:.2f}T"
    if abs(n) >= 1e9:
        return f"{n/1e9:.2f}B"
    if abs(n) >= 1e7:
        return f"{n/1e7:.2f}Cr"
    return f"{n:,.0f}"


def cmd_price(args):
    print(f"{DIM}Fetching price for {args.symbol}...{RESET}")
    data = get_stock_price(args.symbol)
    if data.get("error") and data.get("price", 0) == 0:
        print(f"{RED}Error: {data['error']}{RESET}")
        return

    print(f"\n{BOLD}{data.get('name', args.symbol)}{RESET} ({args.symbol})")
    print(f"  Price:     {BOLD}{data['price']:.2f}{RESET}  {fmt_change(data.get('change_pct', 0))}")
    print(f"  Day:       {data.get('day_low', 0):.2f} — {data.get('day_high', 0):.2f}")
    print(f"  Prev:      {data.get('prev_close', 0):.2f}")
    print(f"  Volume:    {fmt_number(data.get('volume', 0))}")
    print(f"  Mkt Cap:   {fmt_number(data.get('market_cap', 0))}")
    print(f"  Sector:    {data.get('sector', 'N/A')}")
    print(f"  52W:       {data.get('fifty_two_week_low', 0):.2f} — {data.get('fifty_two_week_high', 0):.2f}")


def cmd_info(args):
    print(f"{DIM}Fetching info for {args.symbol}...{RESET}")
    data = get_stock_info(args.symbol)
    if "error" in data:
        print(f"{RED}Error: {data['error']}{RESET}")
        return

    print(f"\n{BOLD}{data.get('name', args.symbol)}{RESET}")
    print(f"  Sector:    {data.get('sector', 'N/A')}")
    print(f"  Industry:  {data.get('industry', 'N/A')}")
    print(f"  Mkt Cap:   {fmt_number(data.get('market_cap', 0))}")
    print(f"  P/E:       {data.get('pe_ratio', 'N/A')}")
    print(f"  EPS:       {data.get('eps', 'N/A')}")
    div_yield = data.get('dividend_yield', 0) or 0
    print(f"  Div Yield: {div_yield * 100:.2f}%")
    print(f"\n{DIM}{data.get('description', '')}{RESET}")


def cmd_scan(args):
    universe = args.universe
    interval = args.interval
    print(f"{DIM}Scanning {universe} ({interval})... this may take a minute{RESET}")
    results = scan_universe(universe, interval)

    if not results:
        print(f"\n{YELLOW}No active signals found.{RESET}")
        return

    print(f"\n{BOLD}Found {len(results)} signal(s):{RESET}\n")

    buys = [r for r in results if r["signal"] == "BUY"]
    sells = [r for r in results if r["signal"] == "SELL"]

    if buys:
        print(f"  {GREEN}{BOLD}BUY SIGNALS:{RESET}")
        for r in buys:
            strength = r["score"] / r["enabled"] if r["enabled"] > 0 else 0
            tag = f" {BOLD}[STRONG]{RESET}" if strength >= 0.8 else ""
            print(f"    {r['name']:20s} {r['price']:>10.2f}  {fmt_change(r['change_pct'])}  Score: {r['score']}/{r['enabled']}{tag}")
        print()

    if sells:
        print(f"  {RED}{BOLD}SELL SIGNALS:{RESET}")
        for r in sells:
            strength = r["score"] / r["enabled"] if r["enabled"] > 0 else 0
            tag = f" {BOLD}[STRONG]{RESET}" if strength >= 0.8 else ""
            print(f"    {r['name']:20s} {r['price']:>10.2f}  {fmt_change(r['change_pct'])}  Score: {r['score']}/{r['enabled']}{tag}")


def cmd_indicator(args):
    print(f"{DIM}Running indicator on {args.symbol} ({args.interval})...{RESET}")
    data = run_indicator(args.symbol, args.interval, args.period)

    if "error" in data:
        print(f"{RED}Error: {data['error']}{RESET}")
        return

    signals = data.get("signal_points", [])
    print(f"\n{BOLD}VEERA'S INDICATOR V3 — {args.symbol} ({args.interval}){RESET}")

    if signals:
        print(f"\n  {len(signals)} signal(s) found (last 10):\n")
        for sp in signals[-10:]:
            strength = sp["score"] / sp["enabled"] if sp["enabled"] > 0 else 0
            color = GREEN if sp["type"] == "BUY" else RED
            tag = f" {BOLD}[STRONG]{RESET}" if strength >= 0.8 else ""
            print(f"    {color}{sp['type']}{RESET}{tag} at {sp.get('time', '?')} — Score: {sp['score']}/{sp['enabled']} ({strength*100:.0f}%)")
    else:
        print(f"\n  {YELLOW}No active signals in this period.{RESET}")

    # Filter status
    filters = data.get("filter_status", {})
    enabled = data.get("enabled_count", 0)
    if filters:
        print(f"\n  {BOLD}Filters ({enabled} enabled):{RESET}")
        for fname, status in filters.items():
            if status.get("enabled"):
                result = f"{GREEN}PASS{RESET}" if status.get("value") else f"{RED}FAIL{RESET}"
                print(f"    {fname}: {result}")


def cmd_news(args):
    print(f"{DIM}Fetching news for {args.symbol}...{RESET}")
    news = get_stock_news(args.symbol, 5)

    if not news:
        print(f"\n{YELLOW}No recent news found.{RESET}")
        return

    print(f"\n{BOLD}Recent News — {args.symbol}:{RESET}\n")
    for i, item in enumerate(news, 1):
        print(f"  {BLUE}{i}. {item['title']}{RESET}")
        if item.get("publisher"):
            print(f"     {DIM}{item['publisher']}{RESET}")
        if item.get("link"):
            print(f"     {DIM}{item['link']}{RESET}")
        print()


def cmd_market(args):
    print(f"{DIM}Fetching market overview...{RESET}")
    data = get_market_overview()

    print(f"\n{BOLD}Market Overview:{RESET}\n")
    for name, info in data.items():
        val = info.get("value", 0)
        chg = info.get("change_pct", 0)
        print(f"  {name:15s} {val:>12,.2f}  {fmt_change(chg)}")


def cmd_movers(args):
    print(f"{DIM}Fetching top movers ({args.universe})...{RESET}")
    data = get_top_movers(args.universe, args.count)

    print(f"\n{GREEN}{BOLD}TOP GAINERS:{RESET}\n")
    for i, s in enumerate(data.get("gainers", []), 1):
        print(f"  {i:2d}. {s['name']:20s} {s['price']:>10.2f}  {fmt_change(s['change_pct'])}")

    print(f"\n{RED}{BOLD}TOP LOSERS:{RESET}\n")
    for i, s in enumerate(data.get("losers", []), 1):
        print(f"  {i:2d}. {s['name']:20s} {s['price']:>10.2f}  {fmt_change(s['change_pct'])}")


def cmd_watchlist(args):
    try:
        with open(WATCHLIST_PATH, "r") as f:
            symbols = json.load(f)
    except Exception:
        symbols = []

    if not symbols:
        print(f"{YELLOW}Watchlist is empty.{RESET}")
        return

    print(f"\n{BOLD}Your Watchlist:{RESET}\n")
    for sym in symbols:
        data = get_stock_price(sym)
        if data.get("price", 0) > 0:
            print(f"  {data.get('name', sym):20s} ({sym:15s})  {data['price']:>10.2f}  {fmt_change(data.get('change_pct', 0))}")
        else:
            print(f"  {sym:20s}  {DIM}Price unavailable{RESET}")


def cmd_add(args):
    symbol = args.symbol.upper()
    try:
        with open(WATCHLIST_PATH, "r") as f:
            wl = json.load(f)
    except Exception:
        wl = []

    if symbol in wl:
        print(f"{YELLOW}{symbol} is already in your watchlist.{RESET}")
        return

    wl.append(symbol)
    os.makedirs(os.path.dirname(WATCHLIST_PATH), exist_ok=True)
    with open(WATCHLIST_PATH, "w") as f:
        json.dump(wl, f, indent=2)
    print(f"{GREEN}Added {symbol} to watchlist.{RESET}")


def cmd_remove(args):
    symbol = args.symbol.upper()
    try:
        with open(WATCHLIST_PATH, "r") as f:
            wl = json.load(f)
    except Exception:
        wl = []

    if symbol not in wl:
        print(f"{YELLOW}{symbol} is not in your watchlist.{RESET}")
        return

    wl.remove(symbol)
    with open(WATCHLIST_PATH, "w") as f:
        json.dump(wl, f, indent=2)
    print(f"{GREEN}Removed {symbol} from watchlist.{RESET}")


def cmd_search(args):
    results = search_stock(args.query)
    if not results:
        print(f"{YELLOW}No results for '{args.query}'.{RESET}")
        return

    print(f"\n{BOLD}Search results:{RESET}\n")
    for r in results:
        print(f"  {r['name']:20s}  {DIM}{r['symbol']}{RESET}")


def cmd_chat(args):
    import re as _re

    message = " ".join(args.message)
    print(f"{DIM}Processing: {message}{RESET}")

    # Use the same smart parser as the dashboard chat
    from app import _process_chat
    result = _process_chat(message)

    response = result.get("response", "No response.")
    tools_used = result.get("tools_used", [])

    # Strip markdown bold for terminal (replace **text** with BOLD text)
    response = _re.sub(r'\*\*(.+?)\*\*', f'{BOLD}\\1{RESET}', response)

    print(f"\n{response}")

    if tools_used:
        tool_names = ", ".join(t["tool"] for t in tools_used)
        print(f"\n{DIM}Tools used: {tool_names}{RESET}")


def main():
    parser = argparse.ArgumentParser(
        description=f"{BOLD}VEERA'S TRADING CLI{RESET}",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="command", help="Available commands")

    # price
    p = sub.add_parser("price", help="Get stock price")
    p.add_argument("symbol", help="Stock symbol (e.g. RELIANCE.NS)")

    # info
    p = sub.add_parser("info", help="Get company info")
    p.add_argument("symbol", help="Stock symbol")

    # scan
    p = sub.add_parser("scan", help="Scan for BUY/SELL signals")
    p.add_argument("universe", nargs="?", default="Nifty 50", help="Universe (default: Nifty 50)")
    p.add_argument("--interval", "-i", default="1d", help="Timeframe (default: 1d)")

    # indicator
    p = sub.add_parser("indicator", help="Run VEERA'S INDICATOR on a stock")
    p.add_argument("symbol", help="Stock symbol")
    p.add_argument("--interval", "-i", default="1d", help="Timeframe (default: 1d)")
    p.add_argument("--period", "-p", default="3mo", help="Data period (default: 3mo)")

    # news
    p = sub.add_parser("news", help="Get stock news")
    p.add_argument("symbol", help="Stock symbol")

    # market
    sub.add_parser("market", help="Market overview (indices)")

    # movers
    p = sub.add_parser("movers", help="Top gainers and losers")
    p.add_argument("universe", nargs="?", default="Nifty 50", help="Universe (default: Nifty 50)")
    p.add_argument("--count", "-n", type=int, default=10, help="Number of results")

    # watchlist
    sub.add_parser("watchlist", help="Show your watchlist")

    # add
    p = sub.add_parser("add", help="Add to watchlist")
    p.add_argument("symbol", help="Stock symbol")

    # remove
    p = sub.add_parser("remove", help="Remove from watchlist")
    p.add_argument("symbol", help="Stock symbol")

    # search
    p = sub.add_parser("search", help="Search for a stock")
    p.add_argument("query", help="Search text")

    # chat
    p = sub.add_parser("chat", help="AI chat (requires ANTHROPIC_API_KEY)")
    p.add_argument("message", nargs="+", help="Your question")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        print(f"\n{BOLD}Examples:{RESET}")
        print(f"  python cli.py price RELIANCE.NS")
        print(f"  python cli.py scan \"Nifty 50\"")
        print(f"  python cli.py indicator INFY.NS --interval 15m")
        print(f"  python cli.py chat \"analyze AAPL\"")
        return

    commands = {
        "price": cmd_price,
        "info": cmd_info,
        "scan": cmd_scan,
        "indicator": cmd_indicator,
        "news": cmd_news,
        "market": cmd_market,
        "movers": cmd_movers,
        "watchlist": cmd_watchlist,
        "add": cmd_add,
        "remove": cmd_remove,
        "search": cmd_search,
        "chat": cmd_chat,
    }

    func = commands.get(args.command)
    if func:
        func(args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
