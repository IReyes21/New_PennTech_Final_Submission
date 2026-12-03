"""Tests for dsl."""
import unittest

from penntech import dsl


class FunctionalTests(unittest.TestCase):
    MARKET = [("AAPL", 139.0, 12.5)]

    def test_parse_reads_nested_forms(self):
        forms = dsl.parse(dsl.tokenize('(stock "AAPL") (profit 1000 15%)'))
        self.assertEqual(forms[0], (dsl.Symbol("stock"), "AAPL"))
        self.assertEqual(forms[1], (dsl.Symbol("profit"), 1000.0, dsl.Symbol("15%")))

    def test_program_output(self):
        lines = dsl.run_dsl('(stock "aapl") (price) (return 30) (profit 1000 15%)', self.MARKET)
        self.assertEqual(lines, ["AAPL Price: $139.00", "30-Day Return: +12.50%",
                                 "Profit on $1000.00 at 15.00%: $1150.00"])

    def test_position_uses_holdings(self):
        lines = dsl.run_dsl('(stock "AAPL") (position)', self.MARKET, holdings=[("AAPL", 3)])
        self.assertEqual(lines, ["AAPL Position: 3 shares = $417.00"])

    def test_evaluate_returns_new_context_and_never_mutates(self):
        before = dsl.Context(market=tuple(self.MARKET))
        after = dsl.evaluate(before, (dsl.Symbol("stock"), "AAPL"))
        self.assertIsNone(before.symbol)
        self.assertEqual(after.symbol, "AAPL")

    def test_errors_are_reported_not_raised(self):
        self.assertEqual(dsl.run_dsl("(price)", self.MARKET), [dsl.NO_STOCK_MESSAGE])
        self.assertEqual(dsl.run_dsl('(stock "AAPL") (return 7)', self.MARKET),
                         ["Error: only the 30-day return is available"])
        self.assertTrue(dsl.run_dsl("(__import__ os)", self.MARKET)[0].startswith("Error: unknown"))
        self.assertTrue(dsl.run_dsl("(profit 100 abc)", self.MARKET)[0].startswith("Error: profit"))

    def test_bad_syntax_raises_dsl_syntax_error(self):
        for bad in ["(price", "price)", '(stock "AAPL)']:
            with self.assertRaises(dsl.DSLSyntaxError):
                dsl.parse(dsl.tokenize(bad))
