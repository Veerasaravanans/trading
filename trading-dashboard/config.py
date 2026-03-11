"""Configuration for VEERA'S TRADING COMMAND CENTER."""

import os

# === SERVER ===
HOST = "127.0.0.1"
PORT = 8000

# === ANTHROPIC API (optional — only needed if NOT using Claude Code for chat) ===
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")

# === AGENT SCHEDULES (minutes) ===
SCANNER_INTERVAL = 15
NEWS_INTERVAL = 30

# === DEFAULT FILTER CONFIG (matches V3 Pine Script defaults) ===
DEFAULT_FILTER_CONFIG = {
    "f1_adx": {"enabled": True, "adx_len": 14, "threshold": 20.0},
    "f2_cooldown": {"enabled": True, "bars": 5},
    "f3_atr": {"enabled": True, "atr_len": 14, "multiplier": 0.5},
    "f4_volume": {"enabled": True, "period": 20, "multiplier": 1.2},
    "f5_htf": {"enabled": False, "timeframe": "60"},
    "f6_rsi": {"enabled": False, "length": 14, "overbought": 70.0, "oversold": 30.0},
    "f7_supertrend": {"enabled": False, "atr_period": 10, "multiplier": 3.0},
    "f8_bb_squeeze": {"enabled": False, "length": 20, "squeeze_mult": 0.5},
    "f9_choppiness": {"enabled": False, "length": 14, "threshold": 61.8},
    "f10_ema": {"enabled": False, "fast": 50, "slow": 200},
    "f11_vwap": {"enabled": False},
    "f12_candle": {"enabled": False, "lookback": 3},
}

# === SCORING ===
SCORE_MODE = "Absolute"  # "Absolute" or "Percentage"
MIN_SCORE_ABS = 3
MIN_SCORE_PCT = 70.0

# === INDICATOR CORE ===
HULL_MA_LENGTH = 20
MACD_FAST = 12
MACD_SLOW = 26
MACD_SIGNAL = 9

# === DATA ===
DEFAULT_PERIOD = "3mo"
DEFAULT_INTERVAL = "1d"
WATCHLIST_FILE = "data/watchlist.json"
