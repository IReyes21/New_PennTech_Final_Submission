import dataclasses
import unittest

from portfolio_functional import (CASH, HOLDINGS, Holding, compound, gain, losers, ranked_by_gain,
                                  symbols, total, value, where, winners, with_price)


class FunctionalTests(unittest.TestCase):
    def test_totals_use_reduce(self):
        self.assertEqual(total(value, HOLDINGS), 8134.40)
        self.assertEqual(total(gain, HOLDINGS), 1134.40)
        self.assertEqual(round(total(value, HOLDINGS) + CASH, 2), 13134.40)

    def test_filters_are_functions_returned_by_a_function(self):
        self.assertEqual(symbols(losers(HOLDINGS)), ("AMD",))
        self.assertEqual(symbols(winners(HOLDINGS)), ("AAPL", "MSFT", "SOFI"))
        big = where(lambda h: value(h) > 2000)
        self.assertEqual(symbols(big(HOLDINGS)), ("AAPL", "MSFT"))

    def test_ranking_returns_new_data(self):
        self.assertEqual(symbols(ranked_by_gain(HOLDINGS)), ("SOFI", "AAPL", "MSFT", "AMD"))
        self.assertEqual(symbols(HOLDINGS), ("AAPL", "MSFT", "AMD", "SOFI"))   # original untouched

    def test_data_is_immutable(self):
        with self.assertRaises(dataclasses.FrozenInstanceError):
            HOLDINGS[0].price = 1.0
        with self.assertRaises(TypeError):
            HOLDINGS[0] = Holding("X", 1, 1, 1)

    def test_with_price_does_not_mutate(self):
        before = tuple(HOLDINGS)
        updated = with_price(HOLDINGS, "AMD", 100.0)
        self.assertEqual(HOLDINGS, before)
        self.assertEqual(symbols(losers(updated)), ())

    def test_functions_are_pure(self):
        self.assertEqual(total(gain, HOLDINGS), total(gain, HOLDINGS))

    def test_recursion(self):
        self.assertEqual(compound(1000, 7, 0), 1000.00)
        self.assertEqual(compound(1000, 7, 3), 1225.04)


if __name__ == "__main__":
    unittest.main()
