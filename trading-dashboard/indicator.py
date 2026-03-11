"""
VEERA'S INDICATOR V3 — Python Implementation
Port of the Pine Script V3 with Hull MA + MACD + 12 confluence filters.
"""

import numpy as np
import pandas as pd
from config import (
    HULL_MA_LENGTH, MACD_FAST, MACD_SLOW, MACD_SIGNAL,
    DEFAULT_FILTER_CONFIG, SCORE_MODE, MIN_SCORE_ABS, MIN_SCORE_PCT,
)


def wma(series: pd.Series, length: int) -> pd.Series:
    """Weighted Moving Average."""
    weights = np.arange(1, length + 1, dtype=float)
    return series.rolling(length).apply(lambda x: np.dot(x, weights) / weights.sum(), raw=True)


def hull_ma(series: pd.Series, length: int) -> pd.Series:
    """Hull Moving Average = WMA(2*WMA(n/2) - WMA(n), sqrt(n))."""
    half = max(length // 2, 1)
    sqrt_len = max(int(round(np.sqrt(length))), 1)
    wma_half = wma(series, half)
    wma_full = wma(series, length)
    return wma(2 * wma_half - wma_full, sqrt_len)


def ema(series: pd.Series, length: int) -> pd.Series:
    """Exponential Moving Average."""
    return series.ewm(span=length, adjust=False).mean()


def rma(series: pd.Series, length: int) -> pd.Series:
    """Running Moving Average (Wilder's smoothing)."""
    return series.ewm(alpha=1.0 / length, adjust=False).mean()


def atr(df: pd.DataFrame, length: int) -> pd.Series:
    """Average True Range."""
    high, low, close = df["High"], df["Low"], df["Close"]
    prev_close = close.shift(1)
    tr = pd.concat([
        high - low,
        (high - prev_close).abs(),
        (low - prev_close).abs(),
    ], axis=1).max(axis=1)
    return rma(tr, length)


def macd(series: pd.Series, fast: int, slow: int, signal: int):
    """MACD line, signal line, histogram."""
    fast_ema = ema(series, fast)
    slow_ema = ema(series, slow)
    macd_line = fast_ema - slow_ema
    signal_line = ema(macd_line, signal)
    histogram = macd_line - signal_line
    return macd_line, signal_line, histogram


def rsi(series: pd.Series, length: int) -> pd.Series:
    """Relative Strength Index."""
    delta = series.diff()
    gain = delta.where(delta > 0, 0.0)
    loss = (-delta).where(delta < 0, 0.0)
    avg_gain = rma(gain, length)
    avg_loss = rma(loss, length)
    rs = avg_gain / avg_loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))


def adx_dmi(df: pd.DataFrame, length: int):
    """ADX and DMI (+DI, -DI)."""
    high, low, close = df["High"], df["Low"], df["Close"]
    up_move = high - high.shift(1)
    down_move = low.shift(1) - low

    plus_dm = pd.Series(np.where((up_move > down_move) & (up_move > 0), up_move, 0.0), index=df.index)
    minus_dm = pd.Series(np.where((down_move > up_move) & (down_move > 0), down_move, 0.0), index=df.index)

    atr_val = atr(df, length)
    plus_di = 100 * rma(plus_dm, length) / atr_val.replace(0, np.nan)
    minus_di = 100 * rma(minus_dm, length) / atr_val.replace(0, np.nan)

    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
    adx_val = rma(dx, length)
    return plus_di, minus_di, adx_val


def supertrend(df: pd.DataFrame, multiplier: float, atr_period: int):
    """Supertrend indicator. Returns (line, direction)."""
    hl2 = (df["High"] + df["Low"]) / 2
    atr_val = atr(df, atr_period)

    upper_band = hl2 + multiplier * atr_val
    lower_band = hl2 - multiplier * atr_val

    st_dir = pd.Series(1, index=df.index)  # 1 = bearish, -1 = bullish
    st_line = pd.Series(np.nan, index=df.index)

    for i in range(1, len(df)):
        if df["Close"].iloc[i] > upper_band.iloc[i - 1]:
            st_dir.iloc[i] = -1
        elif df["Close"].iloc[i] < lower_band.iloc[i - 1]:
            st_dir.iloc[i] = 1
        else:
            st_dir.iloc[i] = st_dir.iloc[i - 1]
            if st_dir.iloc[i] == -1 and lower_band.iloc[i] < lower_band.iloc[i - 1]:
                lower_band.iloc[i] = lower_band.iloc[i - 1]
            if st_dir.iloc[i] == 1 and upper_band.iloc[i] > upper_band.iloc[i - 1]:
                upper_band.iloc[i] = upper_band.iloc[i - 1]

        st_line.iloc[i] = lower_band.iloc[i] if st_dir.iloc[i] == -1 else upper_band.iloc[i]

    return st_line, st_dir


def choppiness_index(df: pd.DataFrame, length: int) -> pd.Series:
    """Choppiness Index — low = trending, high = choppy."""
    atr1 = atr(df, 1)
    atr_sum = atr1.rolling(length).sum()
    highest = df["High"].rolling(length).max()
    lowest = df["Low"].rolling(length).min()
    chop_range = highest - lowest
    chop = pd.Series(np.where(
        chop_range > 0,
        100 * np.log10(atr_sum / chop_range) / np.log10(length),
        50.0
    ), index=df.index)
    return chop


def vwap(df: pd.DataFrame) -> pd.Series:
    """Simple session VWAP approximation using cumulative method."""
    typical_price = (df["High"] + df["Low"] + df["Close"]) / 3
    vol = df["Volume"].replace(0, np.nan)
    cum_tp_vol = (typical_price * vol).cumsum()
    cum_vol = vol.cumsum()
    return cum_tp_vol / cum_vol


def calculate_signals(df: pd.DataFrame, config: dict = None) -> dict:
    """
    Run VEERA'S INDICATOR V3 on OHLCV DataFrame.

    Returns dict with:
        - hull_ma: Series
        - trend_up: Series (bool)
        - macd_line, signal_line: Series
        - buy_signals, sell_signals: Series (bool) — final filtered signals
        - buy_scores, sell_scores: Series (int)
        - filter_status: dict of filter pass/fail for last bar
        - signal_points: list of {index, type, score} for charting
    """
    if config is None:
        config = DEFAULT_FILTER_CONFIG

    close = df["Close"]
    n = len(df)

    # --- Core: Hull MA ---
    hma = hull_ma(close, HULL_MA_LENGTH)
    trend_up = hma > hma.shift(1)
    trend_down = hma < hma.shift(1)
    trend_change_up = trend_up & ~trend_up.shift(1, fill_value=False)
    trend_change_down = trend_down & ~trend_down.shift(1, fill_value=False)

    # --- Core: MACD ---
    macd_line, signal_line, _ = macd(close, MACD_FAST, MACD_SLOW, MACD_SIGNAL)
    macd_bullish = macd_line > macd_line.shift(1)
    macd_bearish = macd_line < macd_line.shift(1)

    # Base conditions
    buy_cond = trend_change_up & macd_bullish
    sell_cond = trend_change_down & macd_bearish

    # --- Filter calculations ---
    buy_scores = pd.Series(0, index=df.index)
    sell_scores = pd.Series(0, index=df.index)
    enabled_count = 0

    # F1: ADX
    f1 = config.get("f1_adx", {})
    if f1.get("enabled"):
        enabled_count += 1
        _, _, adx_val = adx_dmi(df, f1.get("adx_len", 14))
        f1_pass = adx_val > f1.get("threshold", 20)
        buy_scores += f1_pass.astype(int)
        sell_scores += f1_pass.astype(int)

    # F2: Cooldown
    f2 = config.get("f2_cooldown", {})
    cooldown_bars = f2.get("bars", 5)
    if f2.get("enabled"):
        enabled_count += 1
        # Cooldown computed during signal generation below

    # F3: ATR movement
    f3 = config.get("f3_atr", {})
    if f3.get("enabled"):
        enabled_count += 1
        atr_val = atr(df, f3.get("atr_len", 14))
        # ATR movement computed during signal generation below

    # F4: Volume
    f4 = config.get("f4_volume", {})
    if f4.get("enabled"):
        enabled_count += 1
        avg_vol = df["Volume"].rolling(f4.get("period", 20)).mean()
        f4_pass = df["Volume"] >= avg_vol * f4.get("multiplier", 1.2)
        buy_scores += f4_pass.astype(int)
        sell_scores += f4_pass.astype(int)

    # F6: RSI
    f6 = config.get("f6_rsi", {})
    if f6.get("enabled"):
        enabled_count += 1
        rsi_val = rsi(close, f6.get("length", 14))
        buy_scores += (rsi_val < f6.get("overbought", 70)).astype(int)
        sell_scores += (rsi_val > f6.get("oversold", 30)).astype(int)

    # F7: Supertrend
    f7 = config.get("f7_supertrend", {})
    if f7.get("enabled"):
        enabled_count += 1
        st_line, st_dir = supertrend(df, f7.get("multiplier", 3.0), f7.get("atr_period", 10))
        buy_scores += (st_dir < 0).astype(int)
        sell_scores += (st_dir > 0).astype(int)

    # F8: BB Squeeze
    f8 = config.get("f8_bb_squeeze", {})
    if f8.get("enabled"):
        enabled_count += 1
        bb_basis = close.rolling(f8.get("length", 20)).mean()
        bb_dev = close.rolling(f8.get("length", 20)).std()
        bb_width = (bb_dev * 2) / bb_basis.replace(0, np.nan)
        bb_width_avg = bb_width.rolling(f8.get("length", 20)).mean()
        f8_pass = bb_width >= bb_width_avg * f8.get("squeeze_mult", 0.5)
        buy_scores += f8_pass.astype(int)
        sell_scores += f8_pass.astype(int)

    # F9: Choppiness
    f9 = config.get("f9_choppiness", {})
    if f9.get("enabled"):
        enabled_count += 1
        chop = choppiness_index(df, f9.get("length", 14))
        f9_pass = chop < f9.get("threshold", 61.8)
        buy_scores += f9_pass.astype(int)
        sell_scores += f9_pass.astype(int)

    # F10: EMA Alignment
    f10 = config.get("f10_ema", {})
    if f10.get("enabled"):
        enabled_count += 1
        ema_fast = ema(close, f10.get("fast", 50))
        ema_slow = ema(close, f10.get("slow", 200))
        buy_scores += (ema_fast > ema_slow).astype(int)
        sell_scores += (ema_fast < ema_slow).astype(int)

    # F11: VWAP
    f11 = config.get("f11_vwap", {})
    if f11.get("enabled"):
        enabled_count += 1
        vwap_val = vwap(df)
        buy_scores += (close > vwap_val).astype(int)
        sell_scores += (close < vwap_val).astype(int)

    # F12: Candle Pattern
    f12 = config.get("f12_candle", {})
    if f12.get("enabled"):
        enabled_count += 1
        body = (close - df["Open"]).abs()
        upper_wick = df["High"] - pd.concat([close, df["Open"]], axis=1).max(axis=1)
        lower_wick = pd.concat([close, df["Open"]], axis=1).min(axis=1) - df["Low"]

        bull_engulf = (close > df["Open"]) & (close.shift(1) < df["Open"].shift(1)) & \
                      (close > df["Open"].shift(1)) & (df["Open"] < close.shift(1))
        bull_pin = (lower_wick > body * 2) & (upper_wick < body * 0.5) & (body > 0)

        bear_engulf = (close < df["Open"]) & (close.shift(1) > df["Open"].shift(1)) & \
                      (close < df["Open"].shift(1)) & (df["Open"] > close.shift(1))
        bear_pin = (upper_wick > body * 2) & (lower_wick < body * 0.5) & (body > 0)

        lookback = f12.get("lookback", 3)
        buy_pattern = pd.Series(False, index=df.index)
        sell_pattern = pd.Series(False, index=df.index)
        for i in range(lookback):
            buy_pattern |= (bull_engulf.shift(i).fillna(False) | bull_pin.shift(i).fillna(False))
            sell_pattern |= (bear_engulf.shift(i).fillna(False) | bear_pin.shift(i).fillna(False))

        buy_scores += buy_pattern.astype(int)
        sell_scores += sell_pattern.astype(int)

    # --- Signal generation with cooldown + ATR movement ---
    buy_signals = pd.Series(False, index=df.index)
    sell_signals = pd.Series(False, index=df.index)
    final_buy_scores = pd.Series(0, index=df.index)
    final_sell_scores = pd.Series(0, index=df.index)

    last_signal = 0  # 0=none, 1=buy, -1=sell
    last_signal_bar = -999
    hull_at_last_signal = np.nan

    atr_vals = atr(df, f3.get("atr_len", 14)) if f3.get("enabled") else None

    for i in range(n):
        if pd.isna(hma.iloc[i]):
            continue

        b_score = int(buy_scores.iloc[i])
        s_score = int(sell_scores.iloc[i])

        # F2: Cooldown score
        if f2.get("enabled"):
            if (i - last_signal_bar) >= cooldown_bars:
                b_score += 1
                s_score += 1

        # F3: ATR movement score
        if f3.get("enabled") and atr_vals is not None:
            if np.isnan(hull_at_last_signal):
                b_score += 1
                s_score += 1
            else:
                movement = abs(hma.iloc[i] - hull_at_last_signal)
                atr_threshold = atr_vals.iloc[i] * f3.get("multiplier", 0.5)
                if not np.isnan(atr_threshold) and movement >= atr_threshold:
                    b_score += 1
                    s_score += 1

        final_buy_scores.iloc[i] = b_score
        final_sell_scores.iloc[i] = s_score

        # Score check
        if enabled_count > 0:
            if SCORE_MODE == "Absolute":
                buy_ok = b_score >= MIN_SCORE_ABS
                sell_ok = s_score >= MIN_SCORE_ABS
            else:
                buy_ok = (b_score / enabled_count * 100) >= MIN_SCORE_PCT
                sell_ok = (s_score / enabled_count * 100) >= MIN_SCORE_PCT
        else:
            buy_ok = True
            sell_ok = True

        # Final signal
        if buy_cond.iloc[i] and buy_ok and last_signal != 1:
            buy_signals.iloc[i] = True
            last_signal = 1
            last_signal_bar = i
            hull_at_last_signal = hma.iloc[i]

        elif sell_cond.iloc[i] and sell_ok and last_signal != -1:
            sell_signals.iloc[i] = True
            last_signal = -1
            last_signal_bar = i
            hull_at_last_signal = hma.iloc[i]

    # Build signal points for charting
    signal_points = []
    for i in range(n):
        if buy_signals.iloc[i]:
            signal_points.append({
                "time": str(df.index[i]),
                "type": "BUY",
                "score": int(final_buy_scores.iloc[i]),
                "enabled": enabled_count,
                "price": float(df["Low"].iloc[i]),
            })
        elif sell_signals.iloc[i]:
            signal_points.append({
                "time": str(df.index[i]),
                "type": "SELL",
                "score": int(final_sell_scores.iloc[i]),
                "enabled": enabled_count,
                "price": float(df["High"].iloc[i]),
            })

    # Filter status for last bar
    last_idx = n - 1
    filter_status = {
        "enabled_count": enabled_count,
        "buy_score": int(final_buy_scores.iloc[last_idx]) if last_idx >= 0 else 0,
        "sell_score": int(final_sell_scores.iloc[last_idx]) if last_idx >= 0 else 0,
    }

    return {
        "hull_ma": hma,
        "trend_up": trend_up,
        "macd_line": macd_line,
        "signal_line": signal_line,
        "buy_signals": buy_signals,
        "sell_signals": sell_signals,
        "buy_scores": final_buy_scores,
        "sell_scores": final_sell_scores,
        "signal_points": signal_points,
        "filter_status": filter_status,
        "enabled_count": enabled_count,
    }


def get_latest_signal(df: pd.DataFrame, config: dict = None) -> dict:
    """Get the most recent signal for a stock (for scanner)."""
    result = calculate_signals(df, config)
    points = result["signal_points"]

    if not points:
        return {"signal": "NONE", "score": 0, "enabled": result["enabled_count"]}

    latest = points[-1]
    return {
        "signal": latest["type"],
        "score": latest["score"],
        "enabled": latest["enabled"],
        "time": latest["time"],
        "price": latest["price"],
    }
