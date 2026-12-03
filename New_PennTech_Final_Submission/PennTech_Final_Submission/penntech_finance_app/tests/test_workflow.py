"""Tests for workflow."""
import unittest

from penntech import models, workflow
from tests.helpers import make_history, FAKE_DATA


class WorkflowTests(unittest.TestCase):
    ROWS = [
        {"symbol": "AMD", "price": 99.5, "return": 14.0, "volume": 40},
        {"symbol": "SOFI", "price": 29.5, "return": 50.0, "volume": 30},
        {"symbol": "DOWN", "price": 50.0, "return": 12.0, "volume": 20},   # falling trend
        {"symbol": "PLTR", "price": 150.0, "return": 18.0, "volume": 27},  # too expensive
    ]

    def setUp(self):
        self.histories = {
            "AMD": {**FAKE_DATA["AMD"], "symbol": "AMD"},
            "SOFI": {**FAKE_DATA["SOFI"], "symbol": "SOFI"},
            "DOWN": make_history([90.0 - i for i in range(40)], symbol="DOWN"),
            "PLTR": {**FAKE_DATA["PLTR"], "symbol": "PLTR"},
        }
        self.current = models.Portfolio("Test")
        self.current.add_stock(models.Stock("AAPL", 10, 100.0, 0.0))

    def run_it(self, budget=1000):
        return workflow.research_workflow(self.ROWS, self.histories, self.current, budget, 100, 10, 1)

    def test_every_paradigm_contributes_a_stage(self):
        self.assertEqual(
            [st["paradigm"] for st in self.run_it()["stages"]],
            ["Declarative (SQL)", "Imperative", "Declarative (logic)", "Object-oriented", "Functional (DSL)"])

    def test_each_stage_feeds_the_next(self):
        result = self.run_it()
        self.assertEqual(result["buys"], ["SOFI", "AMD"])
        plan = {item["symbol"]: item for item in result["plan"]}
        self.assertEqual(plan["AMD"]["shares"], 5)
        self.assertEqual(plan["SOFI"]["shares"], 16)
        self.assertEqual(result["value_before"], 1000.0)
        self.assertAlmostEqual(result["value_after"], 1000 + 5 * 99.5 + 16 * 29.5)
        dsl_lines = result["stages"][4]["lines"]
        self.assertIn("SOFI Position: 16 shares = $472.00", dsl_lines)

    def test_held_stock_is_not_bought_again(self):
        self.current.add_stock(models.Stock("AMD", 1, 99.5, 0.0))
        self.assertEqual(self.run_it()["buys"], ["SOFI"])

    def test_current_portfolio_is_not_modified(self):
        self.run_it()
        self.assertEqual([s.symbol for s in self.current.stocks], ["AAPL"])

    def test_empty_screen_explains_itself(self):
        result = workflow.research_workflow(self.ROWS, self.histories, self.current, 1000, 5, 10, 1)
        first = result["stages"][0]["lines"]
        self.assertTrue(first[0].startswith("0 of 4 watchlist stocks passed"))
        self.assertTrue(any(line.strip().startswith("AMD: price $99.50 is not under $5.00") for line in first))
        self.assertEqual(result["buys"], [])
        self.assertIn("no stock passed the screen", result["stages"][1]["lines"][0])

    def test_budget_too_small_for_one_share(self):
        result = self.run_it(budget=10)
        self.assertEqual(result["plan"], [])
        self.assertEqual(result["value_after"], result["value_before"])

    def test_missing_history_means_no_buy(self):
        self.histories["AMD"] = None
        self.assertEqual(self.run_it()["buys"], ["SOFI"])
