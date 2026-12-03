import unittest

from portfolio_imperative import CASH, HOLDINGS, analyze, simple_moving_average


class ImperativeTests(unittest.TestCase):
    def test_totals(self):
        r = analyze(HOLDINGS, CASH)
        self.assertEqual(r["total_value"], 8134.40)
        self.assertEqual(r["total_cost"], 7000.00)
        self.assertEqual(r["total_gain"], 1134.40)
        self.assertEqual(r["net_worth"], 13134.40)

    def test_losing_and_best(self):
        r = analyze(HOLDINGS, CASH)
        self.assertEqual(r["losing"], ["AMD"])
        self.assertEqual(r["best"], "SOFI")

    def test_empty_portfolio(self):
        r = analyze([], 100.0)
        self.assertEqual((r["total_value"], r["net_worth"], r["best"]), (0.0, 100.0, None))

    def test_moving_average(self):
        self.assertEqual(simple_moving_average([10, 11, 12, 14], 3), 12.33)

    def test_moving_average_needs_enough_data(self):
        with self.assertRaises(ValueError):
            simple_moving_average([1, 2], 3)


if __name__ == "__main__":
    unittest.main()
