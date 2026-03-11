"""Stock symbol lists for Nifty 50, Nifty 200, and S&P 500."""

NIFTY_50 = [
    "ADANIENT.NS", "ADANIPORTS.NS", "APOLLOHOSP.NS", "ASIANPAINT.NS",
    "AXISBANK.NS", "BAJAJ-AUTO.NS", "BAJFINANCE.NS", "BAJAJFINSV.NS",
    "BEL.NS", "BPCL.NS", "BHARTIARTL.NS", "BRITANNIA.NS",
    "CIPLA.NS", "COALINDIA.NS", "DRREDDY.NS", "EICHERMOT.NS",
    "GRASIM.NS", "HCLTECH.NS", "HDFCBANK.NS", "HDFCLIFE.NS",
    "HEROMOTOCO.NS", "HINDALCO.NS", "HINDUNILVR.NS", "ICICIBANK.NS",
    "ITC.NS", "INDUSINDBK.NS", "INFY.NS", "JSWSTEEL.NS",
    "KOTAKBANK.NS", "LT.NS", "M&M.NS", "MARUTI.NS",
    "NTPC.NS", "NESTLEIND.NS", "ONGC.NS", "POWERGRID.NS",
    "RELIANCE.NS", "SBILIFE.NS", "SHRIRAMFIN.NS", "SBIN.NS",
    "SUNPHARMA.NS", "TCS.NS", "TATACONSUM.NS", "TATAMOTORS.NS",
    "TATASTEEL.NS", "TECHM.NS", "TITAN.NS", "ULTRACEMCO.NS",
    "WIPRO.NS", "ENGINERSIN.NS",
]

# Top 50 S&P 500 by market cap
SP500_TOP50 = [
    "AAPL", "MSFT", "AMZN", "NVDA", "GOOGL", "META", "BRK-B", "LLY",
    "TSM", "AVGO", "JPM", "TSLA", "UNH", "V", "XOM", "MA",
    "PG", "JNJ", "COST", "HD", "ABBV", "MRK", "NFLX", "CRM",
    "BAC", "AMD", "CVX", "KO", "PEP", "LIN", "WMT", "TMO",
    "ADBE", "CSCO", "ACN", "MCD", "DIS", "ABT", "DHR", "ORCL",
    "CMCSA", "VZ", "INTC", "NKE", "PM", "TXN", "NEE", "UPS",
    "QCOM", "IBM",
]

INDICES = {
    "NIFTY_50": "^NSEI",
    "BANK_NIFTY": "^NSEBANK",
    "SP500": "^GSPC",
    "SENSEX": "^BSESN",
}

UNIVERSES = {
    "Nifty 50": NIFTY_50,
    "S&P 500 Top 50": SP500_TOP50,
}


def get_display_name(symbol: str) -> str:
    """Strip .NS suffix for display."""
    return symbol.replace(".NS", "").replace(".BO", "")
