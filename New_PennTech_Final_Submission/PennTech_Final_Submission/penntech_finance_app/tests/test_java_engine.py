"""Tests for java engine."""
import shutil
import subprocess
import unittest
from unittest import mock

from penntech import config, java_engine, models


class JavaEngineTests(unittest.TestCase):
    """The Java classes are compiled and run for real (skipped if no JDK)."""

    @classmethod
    def setUpClass(cls):
        if not java_engine.java_ready():
            raise unittest.SkipTest("Java (javac) is not installed")

    def account(self):
        account = models.Portfolio("Test Owner")
        account.cash = 500.0
        account.add_stock(models.Stock("AAPL", 10, 120.0, 0.0, avg_cost=100.0))
        account.add_stock(models.Stock("MSFT", 5, 200.0, 1.5, avg_cost=190.0))
        return account

    def test_java_and_python_classes_agree(self):
        account = self.account()
        from_java = java_engine.java_portfolio_metrics(account)
        from_python = java_engine.python_portfolio_metrics(account)
        for key in ("holdings_value", "cost", "daily_gain", "unrealized", "cash", "net_worth"):
            self.assertAlmostEqual(from_java[key], from_python[key], places=6, msg=key)
        for symbol, expected in from_python["positions"].items():
            for key, value in expected.items():
                self.assertAlmostEqual(from_java["positions"][symbol][key], value, places=6, msg=(symbol, key))

    def test_known_numbers(self):
        metrics, engine = java_engine.portfolio_metrics(self.account())
        self.assertEqual(engine, "java")
        self.assertEqual(metrics["holdings_value"], 2200.0)
        self.assertEqual(metrics["unrealized"], 250.0)
        self.assertEqual(metrics["net_worth"], 2700.0)

    def test_empty_account(self):
        metrics = java_engine.java_portfolio_metrics(models.Portfolio("Nobody"))
        self.assertEqual((metrics["net_worth"], metrics["positions"]), (0.0, {}))

    def test_java_rejects_bad_input(self):
        done = subprocess.run(
            [shutil.which("java"), "-cp", str(config.JAVA_DIR / "classes"), "PortfolioCli"],
            input="stock AAPL ten 1 1 1\n", capture_output=True, text=True)
        self.assertEqual(done.returncode, 2)

    def test_falls_back_to_python_when_java_fails(self):
        with mock.patch.object(java_engine, "java_portfolio_metrics", side_effect=java_engine.EngineError("no")):
            metrics, engine = java_engine.portfolio_metrics(self.account())
        self.assertEqual(engine, "python-fallback")
        self.assertEqual(metrics["net_worth"], 2700.0)
