"""PARADIGM: IMPERATIVE  --  technical indicators, step by step
Explicit variables, loops and control flow.
"""
import math
import statistics


def rounded(value, digits=2):
    return None if value is None else round(value, digits)


def moving_average(closes, window):
    total = 0.0
    count_seen = 0
    for price in closes[-window:]:
        total += price
        count_seen += 1
    return total / count_seen


def sma_series(closes, window):
    """Simple moving average at every point (None until there is enough data)."""
    out, running = [], 0.0
    for i, price in enumerate(closes):
        running += price
        if i >= window:
            running -= closes[i - window]
        out.append(running / window if i >= window - 1 else None)
    return out


def rsi(closes, period=14):
    """Relative Strength Index (Wilder smoothing); None without enough data."""
    if len(closes) <= period:
        return None
    gains = losses = 0.0
    for i in range(1, period + 1):
        change = closes[i] - closes[i - 1]
        if change > 0:
            gains += change
        else:
            losses -= change
    avg_gain, avg_loss = gains / period, losses / period
    for i in range(period + 1, len(closes)):
        change = closes[i] - closes[i - 1]
        avg_gain = (avg_gain * (period - 1) + max(change, 0.0)) / period
        avg_loss = (avg_loss * (period - 1) + max(-change, 0.0)) / period
    if avg_loss == 0:
        return 50.0 if avg_gain == 0 else 100.0
    return 100 - 100 / (1 + avg_gain / avg_loss)


def volatility(closes, periods_per_year=252):
    """Annualized standard deviation of returns, in percent."""
    returns = [(b - a) / a for a, b in zip(closes, closes[1:]) if a]
    if len(returns) < 2:
        return None
    return statistics.stdev(returns) * math.sqrt(periods_per_year) * 100


def max_drawdown(closes):
    """Largest peak-to-trough fall, in percent (0 or negative)."""
    peak, worst = closes[0], 0.0
    for price in closes:
        if price > peak:
            peak = price
        worst = min(worst, (price - peak) / peak * 100)
    return worst


def analyze_symbol(history):
    """Step 1: read the data. Step 2: calculate. Step 3: report."""
    closes = history["closes"]
    price = closes[-1]
    daily_change = (closes[-1] - closes[-2]) / closes[-2] * 100
    average_5 = moving_average(closes, 5)
    average_20 = moving_average(closes, 20)
    return {
        "symbol": history["symbol"],
        "price": round(price, 2),
        "daily_change": round(daily_change, 2),
        "average_5": round(average_5, 2),
        "average_20": round(average_20, 2),
        "history": [
            {"date": date, "close": round(close, 2)}
            for date, close in zip(history["dates"][-30:], closes[-30:])
        ],
        "as_of": history["dates"][-1],
        "stale": history["stale"],
        "source": "yfinance",
    }


def chart_payload(symbol, range_key, history):
    """Everything the research page needs to draw a chart and show indicators."""
    closes = history["closes"]
    n = len(closes)
    volumes = history.get("volumes") or [0.0] * n
    per_year = 52 if range_key == "5Y" else 252
    sma20, sma50 = sma_series(closes, 20), sma_series(closes, 50)
    price, previous = closes[-1], closes[-2]
    high, low = max(closes), min(closes)
    average_volume = sum(volumes) / n / 1_000_000 if sum(volumes) > 0 else None
    stats = {
        "price": rounded(price),
        "change": rounded(price - previous),
        "change_pct": rounded((price - previous) / previous * 100),
        "period_return": rounded((price - closes[0]) / closes[0] * 100),
        "high": rounded(high),
        "low": rounded(low),
        "pct_of_high": rounded(price / high * 100),
        "rsi14": rounded(rsi(closes)),
        "volatility": rounded(volatility(closes, per_year)),
        "max_drawdown": rounded(max_drawdown(closes)),
        "sma20": rounded(sma20[-1]),
        "sma50": rounded(sma50[-1]),
        "avg_volume": rounded(average_volume),
    }
    return {
        "symbol": symbol,
        "range": range_key,
        "dates": history["dates"],
        "closes": [round(c, 2) for c in closes],
        "volumes": [round(v / 1_000_000, 3) for v in volumes],
        "sma20": [rounded(v) for v in sma20],
        "sma50": [rounded(v) for v in sma50],
        "stats": stats,
        "as_of": history["dates"][-1],
        "stale": history["stale"],
    }
