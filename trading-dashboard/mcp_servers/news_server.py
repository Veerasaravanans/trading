"""
MCP Server: News Fetcher
Fetches financial news and company info via yfinance.
"""

import yfinance as yf
from stock_lists import get_display_name


def get_stock_news(ticker: str, count: int = 5) -> list[dict]:
    """Fetch recent news for a stock via yfinance."""
    try:
        stock = yf.Ticker(ticker)
        news = stock.news or []
        results = []
        for item in news[:count]:
            content = item.get("content", {})
            results.append({
                "title": content.get("title", item.get("title", "No title")),
                "publisher": content.get("provider", {}).get("displayName", "Unknown"),
                "link": content.get("canonicalUrl", {}).get("url", ""),
                "published": content.get("pubDate", ""),
                "summary": content.get("summary", ""),
            })
        return results
    except Exception:
        return []


def get_stock_info(ticker: str) -> dict:
    """Get detailed company information."""
    try:
        stock = yf.Ticker(ticker)
        info = stock.info
        return {
            "ticker": ticker,
            "name": info.get("shortName", get_display_name(ticker)),
            "sector": info.get("sector", "N/A"),
            "industry": info.get("industry", "N/A"),
            "market_cap": info.get("marketCap", 0),
            "pe_ratio": info.get("trailingPE", 0),
            "eps": info.get("trailingEps", 0),
            "dividend_yield": info.get("dividendYield", 0),
            "fifty_two_week_high": info.get("fiftyTwoWeekHigh", 0),
            "fifty_two_week_low": info.get("fiftyTwoWeekLow", 0),
            "avg_volume": info.get("averageVolume", 0),
            "description": info.get("longBusinessSummary", "")[:300],
        }
    except Exception as e:
        return {"ticker": ticker, "error": str(e)}


def get_market_news() -> list[dict]:
    """Get general market news using major index tickers."""
    all_news = []
    for ticker in ["^NSEI", "^GSPC"]:
        news = get_stock_news(ticker, count=3)
        all_news.extend(news)
    # Deduplicate by title
    seen = set()
    unique = []
    for item in all_news:
        if item["title"] not in seen:
            seen.add(item["title"])
            unique.append(item)
    return unique[:10]
