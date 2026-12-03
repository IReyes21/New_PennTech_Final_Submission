"""Tests for indicators."""
import json
import unittest

from penntech import indicators
from tests.helpers import FAKE_DATA


class IndicatorTests(unittest.TestCase):
    def test_moving_average(self):
        self.assertEqual(indicators.moving_average([1, 2, 3, 4, 5, 6], 3), 5.0)
        self.assertEqual(indicators.moving_average([2, 4], 20), 3.0)

    def test_sma_series(self):
        self.assertEqual(indicators.sma_series([1, 2, 3, 4], 2), [None, 1.5, 2.5, 3.5])

    def test_rsi(self):
        self.assertEqual(indicators.rsi([float(i) for i in range(30)]), 100.0)     # only gains
        self.assertEqual(indicators.rsi([30.0 - i for i in range(30)]), 0.0)       # only losses
        self.assertEqual(indicators.rsi([5.0] * 30), 50.0)                         # flat
        self.assertIsNone(indicators.rsi([1.0, 2.0, 3.0]))                         # too short

    def test_volatility_and_drawdown(self):
        self.assertEqual(indicators.volatility([100.0, 100.0, 100.0]), 0.0)
        self.assertIsNone(indicators.volatility([100.0, 101.0]))
        self.assertAlmostEqual(indicators.max_drawdown([100, 120, 90, 110]), -25.0)
        self.assertEqual(indicators.max_drawdown([1, 2, 3]), 0.0)

    def test_chart_payload(self):
        history = {**FAKE_DATA["AAPL"], "stale": False}
        payload = indicators.chart_payload("AAPL", "3M", history)
        self.assertEqual(len(payload["closes"]), 40)
        self.assertEqual(payload["sma20"][:19], [None] * 19)
        self.assertEqual(payload["sma20"][-1], 129.5)                      # mean of 120..139
        self.assertIsNone(payload["sma50"][-1])                            # only 40 bars
        self.assertEqual(payload["stats"]["price"], 139.0)
        self.assertEqual(payload["stats"]["high"], 139.0)
        self.assertEqual(payload["volumes"][0], 50.0)
        json.dumps(payload)                                                # must be JSON-safe
