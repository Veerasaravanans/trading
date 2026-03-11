"""
VEERA'S TRADING COMMAND CENTER — FastAPI Server
Serves dashboard UI + REST API + WebSocket for real-time updates.
"""

import json
import asyncio
import os
from pathlib import Path
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Query
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.requests import Request
from fastapi.responses import JSONResponse
from apscheduler.schedulers.background import BackgroundScheduler

from config import HOST, PORT, DEFAULT_FILTER_CONFIG, WATCHLIST_FILE
from mcp_servers.stock_data_server import (
    get_stock_price, get_stock_history, get_market_overview,
    get_top_movers, search_stock,
)
from mcp_servers.indicator_server import run_indicator, scan_universe
from mcp_servers.news_server import get_stock_news, get_stock_info, get_market_news
from agents import (
    orchestrator, agent_log, active_signals, latest_news, agent_statuses,
    run_scanner_agent, run_analyst_agent, run_news_agent,
)
from stock_lists import UNIVERSES

# ── Scheduler ──
scheduler = BackgroundScheduler()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Start agents on server startup, stop on shutdown."""
    scheduler.start()
    orchestrator.start(scheduler)
    agent_log.add("Server", "VEERA'S TRADING COMMAND CENTER is online")
    yield
    scheduler.shutdown()
    orchestrator.stop()


app = FastAPI(title="VEERA'S TRADING COMMAND CENTER", lifespan=lifespan)

# ── Static files + Templates ──
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")

# ── WebSocket connections ──
ws_clients: list[WebSocket] = []


async def broadcast(message: dict):
    """Send message to all connected WebSocket clients."""
    dead = []
    for ws in ws_clients:
        try:
            await ws.send_json(message)
        except Exception:
            dead.append(ws)
    for ws in dead:
        ws_clients.remove(ws)


# Hook agent log to broadcast
def _on_agent_log(entry):
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            asyncio.ensure_future(broadcast({"type": "agent_log", "data": entry}))
    except Exception:
        pass


agent_log.listeners.append(_on_agent_log)


# ══════════════════════════════════════════════
# ROUTES
# ══════════════════════════════════════════════

@app.get("/")
async def dashboard(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})


# ── Stock Data ──

@app.get("/api/stock/{symbol}")
async def api_stock_data(symbol: str, interval: str = "1d", period: str = "3mo"):
    data = get_stock_history(symbol, interval, period)
    return JSONResponse({"symbol": symbol, "data": data})


@app.get("/api/stock/{symbol}/price")
async def api_stock_price(symbol: str):
    return JSONResponse(get_stock_price(symbol))


@app.get("/api/stock/{symbol}/analysis")
async def api_stock_analysis(symbol: str, interval: str = "1d"):
    analysis = run_analyst_agent(symbol, interval)
    return JSONResponse(analysis)


@app.get("/api/stock/{symbol}/indicator")
async def api_stock_indicator(symbol: str, interval: str = "1d", period: str = "3mo"):
    result = run_indicator(symbol, interval, period)
    return JSONResponse(result)


# ── Market ──

@app.get("/api/market")
async def api_market():
    return JSONResponse(get_market_overview())


@app.get("/api/market/movers")
async def api_movers(universe: str = "Nifty 50"):
    return JSONResponse(get_top_movers(universe))


# ── Scanner ──

@app.get("/api/scan")
async def api_scan(universe: str = "Nifty 50", interval: str = "1d"):
    results = run_scanner_agent(universe, interval)
    return JSONResponse({"universe": universe, "signals": results})


# ── News ──

@app.get("/api/news/{symbol}")
async def api_stock_news(symbol: str):
    news = get_stock_news(symbol)
    info = get_stock_info(symbol)
    return JSONResponse({"news": news, "info": info})


@app.get("/api/news")
async def api_market_news():
    return JSONResponse({"news": latest_news or get_market_news()})


# ── Watchlist ──

def _load_watchlist():
    try:
        with open(WATCHLIST_FILE, "r") as f:
            return json.load(f)
    except Exception:
        return ["RELIANCE.NS", "TCS.NS", "INFY.NS", "AAPL", "MSFT"]


def _save_watchlist(wl):
    os.makedirs(os.path.dirname(WATCHLIST_FILE), exist_ok=True)
    with open(WATCHLIST_FILE, "w") as f:
        json.dump(wl, f, indent=2)


@app.get("/api/watchlist")
async def api_get_watchlist():
    return JSONResponse({"watchlist": _load_watchlist()})


@app.post("/api/watchlist")
async def api_add_watchlist(request: Request):
    body = await request.json()
    symbol = body.get("symbol", "").strip().upper()
    if not symbol:
        return JSONResponse({"error": "No symbol"}, status_code=400)
    wl = _load_watchlist()
    if symbol not in wl:
        wl.append(symbol)
        _save_watchlist(wl)
    return JSONResponse({"watchlist": wl})


@app.delete("/api/watchlist/{symbol}")
async def api_remove_watchlist(symbol: str):
    wl = _load_watchlist()
    symbol = symbol.upper()
    wl = [s for s in wl if s.upper() != symbol]
    _save_watchlist(wl)
    return JSONResponse({"watchlist": wl})


# ── Search ──

@app.get("/api/search")
async def api_search(q: str = ""):
    return JSONResponse({"results": search_stock(q)})


# ── Agents ──

@app.get("/api/agents/status")
async def api_agent_status():
    return JSONResponse({
        "statuses": agent_statuses,
        "active_signals": active_signals,
        "log": agent_log.get_recent(30),
    })


@app.post("/api/agents/scan-now")
async def api_trigger_scan(request: Request):
    body = await request.json()
    universe = body.get("universe", "Nifty 50")
    interval = body.get("interval", "1d")
    results = run_scanner_agent(universe, interval)
    return JSONResponse({"signals": results})


# ── Chat (Smart Trading Assistant) ──

import re

chat_history: list[dict] = []  # In-memory chat log (max 50 messages)


def _fmt_number_chat(n):
    if not n or n == 0:
        return "N/A"
    if abs(n) >= 1e12:
        return f"{n/1e12:.2f}T"
    if abs(n) >= 1e9:
        return f"{n/1e9:.2f}B"
    if abs(n) >= 1e7:
        return f"₹{n/1e7:.2f}Cr"
    return f"{n:,.2f}"


def _change_str(pct):
    if pct > 0:
        return f"+{pct:.2f}%"
    return f"{pct:.2f}%"


def _extract_symbol(text):
    """Try to extract a stock symbol from user text."""
    # Look for explicit symbols like RELIANCE.NS, AAPL, TCS.NS
    match = re.search(r'\b([A-Z]{1,20}(?:\.[A-Z]{1,5})?)\b', text.upper())
    if match:
        sym = match.group(1)
        # Skip common words
        skip = {"THE", "FOR", "AND", "BUY", "SELL", "SHOW", "GET", "WHAT", "HOW",
                "TOP", "NEWS", "SCAN", "RUN", "ADD", "ALL", "TODAY", "PRICE",
                "MARKET", "STOCK", "SIGNALS", "INDICATOR", "GAINERS", "LOSERS",
                "NIFTY", "WATCHLIST", "REMOVE", "INFO", "ANALYZE", "CHECK", "ME", "MY"}
        if sym not in skip:
            return sym
    return None


def _process_chat(message: str) -> dict:
    """Process user message and call appropriate trading tools. Returns response + tools used."""
    msg = message.lower().strip()
    tools_used = []

    # --- PRICE ---
    if any(w in msg for w in ["price", "quote", "how much", "current price", "ltp"]):
        sym = _extract_symbol(message)
        if sym:
            data = get_stock_price(sym)
            tools_used.append({"tool": "get_stock_price"})
            if data.get("price", 0) > 0:
                return {
                    "response": (
                        f"**{data.get('name', sym)}** ({sym})\n\n"
                        f"Price: **{data['price']:.2f}**  |  Change: {_change_str(data.get('change_pct', 0))}\n"
                        f"Day Range: {data.get('day_low', 0):.2f} — {data.get('day_high', 0):.2f}\n"
                        f"Volume: {_fmt_number_chat(data.get('volume', 0))}\n"
                        f"Market Cap: {_fmt_number_chat(data.get('market_cap', 0))}\n"
                        f"52W: {data.get('fifty_two_week_low', 0):.2f} — {data.get('fifty_two_week_high', 0):.2f}"
                    ),
                    "tools_used": tools_used,
                }
            return {"response": f"Could not fetch price for {sym}. Check the symbol.", "tools_used": tools_used}
        return {"response": "Which stock? Try: **price RELIANCE.NS** or **price AAPL**", "tools_used": []}

    # --- TOP MOVERS / GAINERS / LOSERS ---
    if any(w in msg for w in ["gainer", "loser", "mover", "top", "trending", "best performing"]):
        universe = "S&P 500 Top 50" if any(w in msg for w in ["sp500", "s&p", "us ", "american"]) else "Nifty 50"
        data = get_top_movers(universe, 10)
        tools_used.append({"tool": "get_top_movers"})

        lines = [f"**Top Movers — {universe}**\n"]

        if "loser" not in msg:
            lines.append("**GAINERS:**")
            for i, s in enumerate(data.get("gainers", [])[:5], 1):
                lines.append(f"{i}. **{s['name']}** ({s['symbol']}) — {s['price']:.2f}  {_change_str(s['change_pct'])}")
            lines.append("")

        if "gainer" not in msg:
            lines.append("**LOSERS:**")
            for i, s in enumerate(data.get("losers", [])[:5], 1):
                lines.append(f"{i}. **{s['name']}** ({s['symbol']}) — {s['price']:.2f}  {_change_str(s['change_pct'])}")

        return {"response": "\n".join(lines), "tools_used": tools_used}

    # --- SCAN ---
    if any(w in msg for w in ["scan", "signal", "buy signal", "sell signal", "find"]):
        universe = "S&P 500 Top 50" if any(w in msg for w in ["sp500", "s&p", "us "]) else "Nifty 50"
        interval = "15m" if "15m" in msg else ("1h" if "1h" in msg else "1d")
        results = scan_universe(universe, interval)
        tools_used.append({"tool": "scan_universe"})

        if not results:
            return {"response": f"No active signals found in {universe} ({interval}).", "tools_used": tools_used}

        buys = [r for r in results if r["signal"] == "BUY"]
        sells = [r for r in results if r["signal"] == "SELL"]
        lines = [f"**Scan Results — {universe} ({interval})**\n"]
        lines.append(f"Found **{len(results)}** signal(s)\n")

        if buys:
            lines.append("**BUY SIGNALS:**")
            for r in buys:
                strength = r["score"] / r["enabled"] if r["enabled"] > 0 else 0
                tag = " **[STRONG]**" if strength >= 0.8 else ""
                lines.append(f"  {r['name']} — {r['price']:.2f}  {_change_str(r['change_pct'])}  Score: {r['score']}/{r['enabled']}{tag}")
            lines.append("")

        if sells:
            lines.append("**SELL SIGNALS:**")
            for r in sells:
                strength = r["score"] / r["enabled"] if r["enabled"] > 0 else 0
                tag = " **[STRONG]**" if strength >= 0.8 else ""
                lines.append(f"  {r['name']} — {r['price']:.2f}  {_change_str(r['change_pct'])}  Score: {r['score']}/{r['enabled']}{tag}")

        return {"response": "\n".join(lines), "tools_used": tools_used}

    # --- INDICATOR / ANALYZE ---
    if any(w in msg for w in ["indicator", "analyz", "technical", "check", "run indicator"]):
        sym = _extract_symbol(message)
        if sym:
            interval = "15m" if "15m" in msg else ("1h" if "1h" in msg else "1d")
            data = run_indicator(sym, interval)
            tools_used.append({"tool": "run_indicator"})

            if "error" in data:
                return {"response": f"Error: {data['error']}", "tools_used": tools_used}

            signals = data.get("signal_points", [])
            lines = [f"**VEERA'S INDICATOR V3 — {sym} ({interval})**\n"]

            if signals:
                lines.append(f"**{len(signals)} signal(s) found** (last 5):\n")
                for sp in signals[-5:]:
                    strength = sp["score"] / sp["enabled"] if sp["enabled"] > 0 else 0
                    tag = " **[STRONG]**" if strength >= 0.8 else ""
                    lines.append(f"  {sp['type']}{tag} — Score: {sp['score']}/{sp['enabled']} ({strength*100:.0f}%)")
            else:
                lines.append("No active signals in this period.")

            filters = data.get("filter_status", {})
            enabled = data.get("enabled_count", 0)
            if filters:
                lines.append(f"\n**Filters ({enabled} enabled):**")
                for fname, status in filters.items():
                    if status.get("enabled"):
                        result = "PASS" if status.get("value") else "FAIL"
                        lines.append(f"  {fname}: {result}")

            return {"response": "\n".join(lines), "tools_used": tools_used}
        return {"response": "Which stock? Try: **analyze RELIANCE.NS** or **check AAPL**", "tools_used": []}

    # --- NEWS ---
    if "news" in msg:
        sym = _extract_symbol(message)
        if sym:
            news = get_stock_news(sym, 5)
            tools_used.append({"tool": "get_stock_news"})
            if not news:
                return {"response": f"No recent news for {sym}.", "tools_used": tools_used}
            lines = [f"**Recent News — {sym}:**\n"]
            for i, item in enumerate(news, 1):
                lines.append(f"{i}. **{item['title']}**")
                if item.get("publisher"):
                    lines.append(f"   {item['publisher']}")
            return {"response": "\n".join(lines), "tools_used": tools_used}
        else:
            news = get_market_news()
            tools_used.append({"tool": "get_market_news"})
            if not news:
                return {"response": "No market news available.", "tools_used": tools_used}
            lines = ["**Market News:**\n"]
            for i, item in enumerate(news, 1):
                lines.append(f"{i}. **{item['title']}**")
            return {"response": "\n".join(lines), "tools_used": tools_used}

    # --- MARKET OVERVIEW ---
    if any(w in msg for w in ["market", "index", "indices", "nifty", "sensex", "overview"]):
        data = get_market_overview()
        tools_used.append({"tool": "get_market_overview"})
        lines = ["**Market Overview:**\n"]
        for name, info in data.items():
            lines.append(f"  {name}: **{info.get('value', 0):,.2f}**  ({_change_str(info.get('change_pct', 0))})")
        return {"response": "\n".join(lines), "tools_used": tools_used}

    # --- WATCHLIST ---
    if "watchlist" in msg:
        if "add" in msg:
            sym = _extract_symbol(message)
            if sym:
                wl = _load_watchlist()
                if sym not in wl:
                    wl.append(sym)
                    _save_watchlist(wl)
                return {"response": f"Added **{sym}** to watchlist. Current: {', '.join(wl)}", "tools_used": [{"tool": "manage_watchlist"}]}
        elif "remove" in msg:
            sym = _extract_symbol(message)
            if sym:
                wl = _load_watchlist()
                wl = [s for s in wl if s.upper() != sym]
                _save_watchlist(wl)
                return {"response": f"Removed **{sym}**. Current: {', '.join(wl)}", "tools_used": [{"tool": "manage_watchlist"}]}

        wl = _load_watchlist()
        tools_used.append({"tool": "get_watchlist"})
        if not wl:
            return {"response": "Watchlist is empty.", "tools_used": tools_used}
        lines = ["**Your Watchlist:**\n"]
        for sym in wl:
            data = get_stock_price(sym)
            if data.get("price", 0) > 0:
                lines.append(f"  **{data.get('name', sym)}** ({sym}) — {data['price']:.2f}  {_change_str(data.get('change_pct', 0))}")
            else:
                lines.append(f"  {sym} — Price unavailable")
        return {"response": "\n".join(lines), "tools_used": tools_used}

    # --- INFO ---
    if any(w in msg for w in ["info", "about", "company", "detail", "fundamental"]):
        sym = _extract_symbol(message)
        if sym:
            data = get_stock_info(sym)
            tools_used.append({"tool": "get_stock_info"})
            return {
                "response": (
                    f"**{data.get('name', sym)}** ({sym})\n\n"
                    f"Sector: {data.get('sector', 'N/A')}  |  Industry: {data.get('industry', 'N/A')}\n"
                    f"Market Cap: {_fmt_number_chat(data.get('market_cap', 0))}\n"
                    f"P/E: {data.get('pe_ratio', 'N/A')}  |  EPS: {data.get('eps', 'N/A')}\n"
                    f"52W: {data.get('fifty_two_week_low', 0):.2f} — {data.get('fifty_two_week_high', 0):.2f}\n\n"
                    f"{data.get('description', '')}"
                ),
                "tools_used": tools_used,
            }

    # --- FALLBACK: try as a stock symbol ---
    sym = _extract_symbol(message)
    if sym:
        data = get_stock_price(sym)
        if data.get("price", 0) > 0:
            tools_used.append({"tool": "get_stock_price"})
            return {
                "response": (
                    f"**{data.get('name', sym)}** ({sym})\n\n"
                    f"Price: **{data['price']:.2f}**  |  Change: {_change_str(data.get('change_pct', 0))}\n"
                    f"Volume: {_fmt_number_chat(data.get('volume', 0))}  |  "
                    f"Market Cap: {_fmt_number_chat(data.get('market_cap', 0))}"
                ),
                "tools_used": tools_used,
            }

    # --- HELP ---
    return {
        "response": (
            "**VEERA'S Trading Assistant**\n\n"
            "Try these commands:\n"
            "  **price RELIANCE.NS** — Current stock price\n"
            "  **top gainers** — Today's best performers\n"
            "  **scan nifty 50** — Scan for BUY/SELL signals\n"
            "  **analyze INFY.NS** — Run VEERA'S INDICATOR\n"
            "  **news TCS.NS** — Recent news\n"
            "  **market** — Index overview\n"
            "  **watchlist** — Your watchlist\n"
            "  **info AAPL** — Company details"
        ),
        "tools_used": [],
    }


@app.post("/api/chat")
async def api_chat(request: Request):
    """Chat endpoint — smart trading assistant that calls tools directly."""
    body = await request.json()
    user_message = body.get("message", "").strip()
    if not user_message:
        return JSONResponse({"error": "Empty message"}, status_code=400)

    try:
        result = await asyncio.get_event_loop().run_in_executor(
            None, lambda: _process_chat(user_message)
        )

        # Save to chat history
        chat_history.append({"role": "user", "content": user_message})
        chat_history.append({"role": "assistant", "content": result["response"]})
        while len(chat_history) > 50:
            chat_history.pop(0)

        return JSONResponse({
            "response": result["response"],
            "tools_used": result["tools_used"],
        })
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)


@app.get("/api/chat/history")
async def api_chat_history():
    return JSONResponse({"history": chat_history[-50:]})


# ── WebSocket ──

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    ws_clients.append(websocket)
    agent_log.add("Server", "Client connected via WebSocket")
    try:
        while True:
            data = await websocket.receive_text()
            # Handle client messages if needed
            msg = json.loads(data)
            if msg.get("type") == "ping":
                await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        ws_clients.remove(websocket)
        agent_log.add("Server", "Client disconnected")


# ══════════════════════════════════════════════
# MAIN
# ══════════════════════════════════════════════

if __name__ == "__main__":
    import uvicorn
    print("\n" + "=" * 60)
    print("  VEERA'S TRADING COMMAND CENTER")
    print(f"  Open http://{HOST}:{PORT} in your browser")
    print("=" * 60 + "\n")
    uvicorn.run(app, host=HOST, port=PORT)
