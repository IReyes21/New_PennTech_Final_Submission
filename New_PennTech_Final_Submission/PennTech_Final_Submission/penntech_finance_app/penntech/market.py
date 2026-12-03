"""SHARED LIVE DATA  (used by every feature below)
Prices are usually delayed ~15 minutes. Lookups are cached briefly and
callers must handle MarketDataError.
"""
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import yfinance as yf


CACHE_TTL_SECONDS = 60
SYMBOL_PATTERN = re.compile(r"^[A-Z0-9.\-]{1,10}$")

# chart range -> (yfinance period, interval)
RANGES = {
    "1M": ("1mo", "1d"),
    "3M": ("3mo", "1d"),
    "6M": ("6mo", "1d"),
    "1Y": ("1y", "1d"),
    "5Y": ("5y", "1wk"),
}
PERIOD_TO_INTERVAL = {period: interval for period, interval in RANGES.values()}

_cache = {}
_cache_lock = threading.Lock()


class MarketDataError(Exception):
    """Raised when market data cannot be retrieved for a symbol."""


def normalize_symbol(raw):
    """Upper-case and validate a ticker symbol; raises ValueError if invalid."""
    symbol = str(raw or "").strip().upper()
    if not SYMBOL_PATTERN.match(symbol):
        raise ValueError(f"Invalid ticker symbol: {raw!r}")
    return symbol


def _download(symbol, period="3mo"):
    """Fetch daily (or weekly for 5 years) bars for one symbol from Yahoo Finance."""
    interval = PERIOD_TO_INTERVAL.get(period, "1d")
    try:
        frame = yf.Ticker(symbol).history(period=period, interval=interval, auto_adjust=False)
    except Exception as exc:  # yfinance raises many different error types
        raise MarketDataError(f"Could not reach market data for {symbol}: {exc}") from exc

    if frame is None or frame.empty or "Close" not in frame:
        raise MarketDataError(f"No price data found for {symbol}")
    frame = frame.dropna(subset=["Close"])
    if len(frame) < 2:
        raise MarketDataError(f"Not enough price history for {symbol}")

    if "Volume" in frame:
        volumes = [float(v) if v == v else 0.0 for v in frame["Volume"]]
    else:
        volumes = [0.0] * len(frame)
    return {
        "symbol": symbol,
        "closes": [float(value) for value in frame["Close"]],
        "dates": [stamp.strftime("%Y-%m-%d") for stamp in frame.index],
        "volumes": volumes,
        "volume_millions": volumes[-1] / 1_000_000,
        "fetched_at": time.time(),
    }


def get_history(symbol, period="3mo"):
    """Return cached or fresh price history for a symbol.

    If Yahoo cannot be reached but an older copy exists, that copy is returned
    with stale=True so the app keeps working.
    """
    symbol = normalize_symbol(symbol)
    key = (symbol, period)
    with _cache_lock:
        cached = _cache.get(key)
    if cached and time.time() - cached["fetched_at"] < CACHE_TTL_SECONDS:
        return {**cached, "stale": False}

    try:
        fresh = _download(symbol, period)
    except MarketDataError:
        if cached:
            return {**cached, "stale": True}
        raise
    with _cache_lock:
        _cache[key] = fresh
    return {**fresh, "stale": False}


def get_histories(symbols, period="3mo"):
    """Fetch several symbols in parallel; failed symbols map to None."""

    def safe_fetch(symbol):
        try:
            return get_history(symbol, period)
        except (MarketDataError, ValueError):
            return None

    unique = list(dict.fromkeys(symbols))
    if not unique:
        return {}
    with ThreadPoolExecutor(max_workers=min(8, len(unique))) as pool:
        results = list(pool.map(safe_fetch, unique))
    return dict(zip(unique, results))


def thirty_day_return(dates, closes):
    """Percent change from the last close on or before 30 days ago to the latest close."""
    latest = datetime.strptime(dates[-1], "%Y-%m-%d")
    cutoff = latest - timedelta(days=30)
    base = closes[0]
    for date_text, close in zip(dates, closes):
        if datetime.strptime(date_text, "%Y-%m-%d") <= cutoff:
            base = close
    return (closes[-1] - base) / base * 100


def summarize(history):
    """Reduce a history to the numbers the dashboard, portfolio and DSL use."""
    closes = history["closes"]
    return {
        "price": closes[-1],
        "daily_change": (closes[-1] - closes[-2]) / closes[-2] * 100,
        "return_30d": thirty_day_return(history["dates"], closes),
        "volume_millions": history["volume_millions"],
        "as_of": history["dates"][-1],
        "stale": history["stale"],
    }


def search_symbols(query):
    """Suggest tickers for what the user typed (ticker or company name).

    Uses Yahoo's search when available. The typed text is always offered as a
    ticker too, so any valid symbol can be opened even when search is offline.
    """
    query = str(query or "").strip()
    if not query or len(query) > 40:
        return []
    results = []
    try:
        for quote in yf.Search(query, max_results=8).quotes:
            symbol = str(quote.get("symbol", "")).upper()
            if quote.get("quoteType") in ("EQUITY", "ETF") and SYMBOL_PATTERN.match(symbol):
                results.append({
                    "symbol": symbol,
                    "name": quote.get("shortname") or quote.get("longname") or "",
                    "exchange": quote.get("exchDisp") or "",
                })
    except Exception:  # search is a convenience; never let it break the page
        pass
    try:
        typed = normalize_symbol(query)
        if all(r["symbol"] != typed for r in results):
            results.append({"symbol": typed, "name": "Open this ticker", "exchange": "", "typed": True})
    except ValueError:
        pass
    return results[:8]
