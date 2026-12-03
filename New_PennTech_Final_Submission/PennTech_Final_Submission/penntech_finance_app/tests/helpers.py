"""Shared test helpers: fake price data, a fake yfinance, and a test base class with a
temporary database. Everything is offline.

Run the tests with:  python -m unittest -v
"""
import os
import tempfile
import unittest

import pandas as pd

from unittest import mock

from penntech import config, market


def make_history(closes, volume_millions=10.0, end="2026-10-20", symbol="TEST"):
    dates = [d.strftime("%Y-%m-%d") for d in pd.bdate_range(end=end, periods=len(closes))]
    return {
        "symbol": symbol, "closes": closes, "dates": dates,
        "volumes": [volume_millions * 1_000_000] * len(closes),
        "volume_millions": volume_millions, "fetched_at": 0, "stale": False,
    }


FAKE_DATA = {
    "AAPL": make_history([100 + i for i in range(40)], 50),      # price 139
    "AMD": make_history([80 + i * 0.5 for i in range(40)], 40),  # under $100
    "SOFI": make_history([10 + i * 0.5 for i in range(40)], 30),
    "PLTR": make_history([150.0] * 40, 20),                      # over $100
}
STALE = set()   # symbols the fake provider reports as stale


def fake_get_history(symbol, period="3mo"):
    symbol = market.normalize_symbol(symbol)
    if symbol not in FAKE_DATA:
        raise market.MarketDataError(f"No price data found for {symbol}")
    return {**FAKE_DATA[symbol], "symbol": symbol, "stale": symbol in STALE}


class DatabaseTestCase(unittest.TestCase):
    """Gives each test its own temporary database file."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        patcher = mock.patch.object(config, "DB_PATH", os.path.join(tmp.name, "test.db"))
        patcher.start()
        self.addCleanup(patcher.stop)
        patcher = mock.patch.object(market, "get_history", fake_get_history)
        patcher.start()
        self.addCleanup(patcher.stop)
        STALE.clear()


class FakeYF:
    """Stands in for the yfinance module."""

    def __init__(self, frame):
        class Ticker:
            def __init__(self, symbol):
                pass

            def history(self, **kwargs):
                return frame

        self.Ticker = Ticker
