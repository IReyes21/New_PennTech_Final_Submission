"""Tests for models."""
import unittest

from penntech import models


class ObjectOrientedTests(unittest.TestCase):
    def test_refresh_updates_value_and_gain(self):
        portfolio = models.Portfolio("Test")
        portfolio.add_stock(models.Stock("AAPL", 10, 100.0, 0.0))
        portfolio.refresh_prices({"AAPL": {"price": 110.0, "daily_change": 10.0}})
        self.assertEqual(portfolio.total_value(), 1100.0)
        self.assertAlmostEqual(portfolio.total_gain(), 100.0)

    def test_cost_basis_and_net_worth(self):
        portfolio = models.Portfolio("Test")
        portfolio.cash = 500.0
        portfolio.add_stock(models.Stock("AAPL", 10, 120.0, 0.0, avg_cost=100.0))
        self.assertEqual(portfolio.total_cost(), 1000.0)
        self.assertEqual(portfolio.total_unrealized(), 200.0)
        self.assertEqual(portfolio.net_worth(), 1700.0)
