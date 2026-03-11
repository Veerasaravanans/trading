"""
Agent Orchestrator + 4 AI Agents for VEERA'S TRADING COMMAND CENTER.

Agents:
1. Scanner Agent — periodic stock scanning for signals
2. Analyst Agent — deep analysis on demand
3. News Agent — periodic news monitoring
4. Signal Agent — combines technical + news for confirmed signals
"""

import asyncio
import json
import logging
from datetime import datetime
from typing import Callable

from mcp_servers.stock_data_server import get_stock_price, get_top_movers
from mcp_servers.indicator_server import run_indicator, scan_universe
from mcp_servers.news_server import get_stock_news, get_stock_info, get_market_news
from config import DEFAULT_FILTER_CONFIG, SCANNER_INTERVAL, NEWS_INTERVAL

logger = logging.getLogger("agents")


class AgentLog:
    """Stores agent activity for the dashboard."""

    def __init__(self, max_entries: int = 200):
        self.entries: list[dict] = []
        self.max_entries = max_entries
        self.listeners: list[Callable] = []

    def add(self, agent: str, action: str, status: str = "info", data: dict = None):
        entry = {
            "time": datetime.now().strftime("%H:%M:%S"),
            "agent": agent,
            "action": action,
            "status": status,  # "info", "signal", "error"
            "data": data,
        }
        self.entries.append(entry)
        if len(self.entries) > self.max_entries:
            self.entries = self.entries[-self.max_entries:]

        # Notify listeners
        for listener in self.listeners:
            try:
                listener(entry)
            except Exception:
                pass

    def get_recent(self, count: int = 50) -> list[dict]:
        return self.entries[-count:]


# Global shared state
agent_log = AgentLog()
active_signals: list[dict] = []
latest_news: list[dict] = []
agent_statuses: dict = {
    "scanner": {"status": "idle", "last_run": None},
    "analyst": {"status": "idle", "last_run": None},
    "news": {"status": "idle", "last_run": None},
    "signal": {"status": "idle", "last_run": None},
}


def _load_watchlist() -> list[str]:
    """Load watchlist from file."""
    try:
        with open("data/watchlist.json", "r") as f:
            return json.load(f)
    except Exception:
        return ["RELIANCE.NS", "TCS.NS", "INFY.NS", "AAPL", "MSFT"]


# ─────────────────────────────────────────────
# AGENT 1: SCANNER
# ─────────────────────────────────────────────

def run_scanner_agent(universe: str = "Nifty 50", interval: str = "1d",
                      filter_config: dict = None):
    """
    Scanner Agent: Scans a stock universe for active BUY/SELL signals.
    Runs periodically every SCANNER_INTERVAL minutes.
    """
    global active_signals
    agent_statuses["scanner"]["status"] = "running"
    agent_log.add("Scanner", f"Starting scan of {universe}...")

    try:
        config = filter_config or DEFAULT_FILTER_CONFIG
        results = scan_universe(universe, interval, "3mo", config)

        active_signals = results
        agent_statuses["scanner"]["status"] = "idle"
        agent_statuses["scanner"]["last_run"] = datetime.now().strftime("%H:%M:%S")

        buy_count = sum(1 for r in results if r["signal"] == "BUY")
        sell_count = sum(1 for r in results if r["signal"] == "SELL")

        agent_log.add(
            "Scanner",
            f"Scan complete: {buy_count} BUY, {sell_count} SELL signals found",
            status="signal" if results else "info",
            data={"buy": buy_count, "sell": sell_count, "total": len(results)},
        )

        # Trigger Signal Agent for confirmed signals
        for sig in results:
            if sig["score"] >= 3:
                run_signal_agent(sig)

        return results

    except Exception as e:
        agent_statuses["scanner"]["status"] = "error"
        agent_log.add("Scanner", f"Error: {str(e)}", status="error")
        return []


# ─────────────────────────────────────────────
# AGENT 2: ANALYST
# ─────────────────────────────────────────────

def run_analyst_agent(ticker: str, interval: str = "1d") -> dict:
    """
    Analyst Agent: Deep analysis of a single stock.
    Called when user clicks a stock OR when Scanner finds a signal.
    """
    agent_statuses["analyst"]["status"] = "running"
    agent_log.add("Analyst", f"Analyzing {ticker}...")

    try:
        # Call all 3 MCP servers
        indicator_data = run_indicator(ticker, interval)
        stock_info = get_stock_info(ticker)
        news = get_stock_news(ticker, count=5)
        price_data = get_stock_price(ticker)

        analysis = {
            "ticker": ticker,
            "price": price_data,
            "info": stock_info,
            "indicator": indicator_data,
            "news": news,
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }

        agent_statuses["analyst"]["status"] = "idle"
        agent_statuses["analyst"]["last_run"] = datetime.now().strftime("%H:%M:%S")
        agent_log.add("Analyst", f"Analysis of {ticker} complete", data={"ticker": ticker})

        return analysis

    except Exception as e:
        agent_statuses["analyst"]["status"] = "error"
        agent_log.add("Analyst", f"Error analyzing {ticker}: {str(e)}", status="error")
        return {"error": str(e)}


# ─────────────────────────────────────────────
# AGENT 3: NEWS
# ─────────────────────────────────────────────

def run_news_agent():
    """
    News Agent: Fetches news for watchlisted stocks.
    Runs periodically every NEWS_INTERVAL minutes.
    """
    global latest_news
    agent_statuses["news"]["status"] = "running"
    agent_log.add("News", "Fetching market news...")

    try:
        watchlist = _load_watchlist()

        all_news = []
        # Market-level news
        market_news = get_market_news()
        all_news.extend(market_news)

        # Watchlist stock news
        for sym in watchlist[:10]:  # Limit to avoid rate limiting
            news = get_stock_news(sym, count=2)
            for item in news:
                item["ticker"] = sym
            all_news.extend(news)

        latest_news = all_news
        agent_statuses["news"]["status"] = "idle"
        agent_statuses["news"]["last_run"] = datetime.now().strftime("%H:%M:%S")
        agent_log.add("News", f"Fetched {len(all_news)} news items")

        return all_news

    except Exception as e:
        agent_statuses["news"]["status"] = "error"
        agent_log.add("News", f"Error: {str(e)}", status="error")
        return []


# ─────────────────────────────────────────────
# AGENT 4: SIGNAL (Confirmation)
# ─────────────────────────────────────────────

def run_signal_agent(scan_result: dict) -> dict:
    """
    Signal Agent: Confirms signals by combining technical + context.
    Called by Scanner Agent when a strong signal is found.
    """
    agent_statuses["signal"]["status"] = "running"
    ticker = scan_result["symbol"]

    try:
        score = scan_result["score"]
        enabled = scan_result["enabled"]
        signal_type = scan_result["signal"]
        confidence = (score / enabled * 100) if enabled > 0 else 0

        # Determine confirmation level
        if confidence >= 80:
            level = "STRONG"
        elif confidence >= 60:
            level = "MODERATE"
        else:
            level = "WEAK"

        confirmed = {
            "ticker": ticker,
            "signal": signal_type,
            "score": score,
            "enabled": enabled,
            "confidence": round(confidence, 1),
            "level": level,
            "time": datetime.now().strftime("%H:%M:%S"),
        }

        agent_statuses["signal"]["status"] = "idle"
        agent_statuses["signal"]["last_run"] = datetime.now().strftime("%H:%M:%S")

        agent_log.add(
            "Signal",
            f"{level} {signal_type} on {ticker} (confidence: {confidence:.0f}%)",
            status="signal",
            data=confirmed,
        )

        return confirmed

    except Exception as e:
        agent_statuses["signal"]["status"] = "error"
        agent_log.add("Signal", f"Error: {str(e)}", status="error")
        return {"error": str(e)}


# ─────────────────────────────────────────────
# ORCHESTRATOR
# ─────────────────────────────────────────────

class AgentOrchestrator:
    """Manages agent scheduling and coordination."""

    def __init__(self):
        self.running = False

    def start(self, scheduler):
        """Register agents with APScheduler."""
        self.running = True
        agent_log.add("Orchestrator", "Starting all agents...")

        # Scanner: every SCANNER_INTERVAL minutes
        scheduler.add_job(
            run_scanner_agent,
            "interval",
            minutes=SCANNER_INTERVAL,
            id="scanner_job",
            replace_existing=True,
        )

        # News: every NEWS_INTERVAL minutes
        scheduler.add_job(
            run_news_agent,
            "interval",
            minutes=NEWS_INTERVAL,
            id="news_job",
            replace_existing=True,
        )

        agent_log.add(
            "Orchestrator",
            f"Agents scheduled: Scanner every {SCANNER_INTERVAL}min, News every {NEWS_INTERVAL}min",
        )

    def stop(self):
        self.running = False
        agent_log.add("Orchestrator", "All agents stopped")


orchestrator = AgentOrchestrator()
