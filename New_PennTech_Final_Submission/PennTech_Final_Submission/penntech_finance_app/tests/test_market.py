"""Tests for market."""
import unittest
from types import SimpleNamespace
from unittest import mock
import pandas as pd

from penntech import market
from tests.helpers import make_history, FAKE_DATA, FakeYF


class MarketDataTests(unittest.TestCase):
    def test_thirty_day_return_uses_price_30_days_back(self):
        history = make_history([100.0] * 20 + [110.0] * 20)
        self.assertAlmostEqual(market.thirty_day_return(history["dates"], history["closes"]), 10.0)

    def test_normalize_symbol(self):
        self.assertEqual(market.normalize_symbol(" aapl "), "AAPL")
        self.assertEqual(market.normalize_symbol("brk-b"), "BRK-B")
        for bad in ["", "AA PL", "AAPL;DROP", "WAYTOOLONGSYMBOL"]:
            with self.assertRaises(ValueError):
                market.normalize_symbol(bad)

    def test_download_parses_yfinance_frame(self):
        frame = pd.DataFrame(
            {"Close": [10.0, 11.0, 12.0], "Volume": [1_000_000, 2_000_000, 3_000_000]},
            index=pd.to_datetime(["2026-10-16", "2026-10-19", "2026-10-20"]),
        )
        with mock.patch.object(market, "yf", FakeYF(frame)):
            result = market._download("AAPL")
        self.assertEqual(result["closes"], [10.0, 11.0, 12.0])
        self.assertEqual(result["dates"][-1], "2026-10-20")
        self.assertEqual(result["volume_millions"], 3.0)
        self.assertEqual(result["volumes"], [1_000_000, 2_000_000, 3_000_000])

    def test_download_empty_frame_raises(self):
        with mock.patch.object(market, "yf", FakeYF(pd.DataFrame())):
            with self.assertRaises(market.MarketDataError):
                market._download("NOPE")

    def test_cache_is_per_period_and_serves_stale_copy_when_download_fails(self):
        market._cache.clear()
        market._cache[("AAPL", "3mo")] = {**FAKE_DATA["AAPL"], "fetched_at": 0}
        with mock.patch.object(market, "_download", side_effect=market.MarketDataError("down")):
            self.assertTrue(market.get_history("AAPL", "3mo")["stale"])
            with self.assertRaises(market.MarketDataError):   # nothing cached for 1y
                market.get_history("AAPL", "1y")
        market._cache.clear()

    def test_search_offers_the_typed_ticker_even_when_yahoo_search_is_down(self):
        with mock.patch.object(market, "yf", SimpleNamespace()):   # no Search attribute
            results = market.search_symbols("aapl")
        self.assertEqual([r["symbol"] for r in results], ["AAPL"])
        self.assertTrue(results[0]["typed"])                               # marked as the typed fallback
        self.assertEqual(market.search_symbols(""), [])
        self.assertEqual(market.search_symbols("x" * 50), [])

    def test_search_uses_yahoo_results(self):
        quotes = [{"symbol": "TSLA", "quoteType": "EQUITY", "shortname": "Tesla, Inc.", "exchDisp": "NASDAQ"},
                  {"symbol": "BAD;SYM", "quoteType": "EQUITY"}, {"symbol": "XYZ", "quoteType": "FUTURE"}]
        fake = SimpleNamespace(Search=lambda q, max_results=8: SimpleNamespace(quotes=quotes))
        with mock.patch.object(market, "yf", fake):
            results = market.search_symbols("tesla")
        self.assertEqual(results[0], {"symbol": "TSLA", "name": "Tesla, Inc.", "exchange": "NASDAQ"})
        self.assertNotIn("BAD;SYM", [r["symbol"] for r in results])
        self.assertNotIn("XYZ", [r["symbol"] for r in results])
