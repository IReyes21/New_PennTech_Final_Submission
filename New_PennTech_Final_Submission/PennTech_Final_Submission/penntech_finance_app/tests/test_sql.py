"""Tests for sql."""
import sqlite3
import unittest
from itertools import count

from penntech import config, ledger, logic, screening


class SqlFilesTests(unittest.TestCase):
    def test_sql_lives_in_files(self):
        for name in ("schema.sql", "screener.sql", "screener_table.sql", "ledger_summary.sql"):
            self.assertTrue((config.SQL_DIR / name).read_text().strip(), name)
        self.assertIn("SELECT", screening.SCREENER_SQL)

    def test_view_matches_the_python_ledger_replay(self):
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        conn.executescript(ledger.SCHEMA)
        orders = [("A", "BUY", 10, 5.0), ("A", "SELL", 4, 6.0), ("B", "BUY", 3, 10.0), ("B", "SELL", 3, 12.0)]
        conn.executemany("INSERT INTO trades (ts, symbol, side, shares, price) VALUES ('t', ?, ?, ?, ?)", orders)
        activity = {r["symbol"]: dict(r) for r in ledger.ledger_activity(conn)}
        positions, _, _ = ledger.positions_from_trades(ledger.load_trades(conn))
        self.assertEqual(activity["A"]["shares"], positions["A"][0])
        self.assertEqual(activity["B"]["shares"], 0)
        self.assertNotIn("B", positions)
        self.assertEqual((activity["A"]["bought"], activity["A"]["sold"], activity["A"]["orders"]), (50.0, 24.0, 2))
        conn.close()


class DeclarativeTests(unittest.TestCase):
    ROWS = [
        {"symbol": "AMD", "price": 82.0, "return": 14.0, "volume": 42},
        {"symbol": "SOFI", "price": 18.0, "return": 21.0, "volume": 31},
        {"symbol": "PLTR", "price": 150.0, "return": 18.0, "volume": 27},   # too expensive
        {"symbol": "SLOW", "price": 20.0, "return": 2.0, "volume": 30},     # weak return
        {"symbol": "THIN", "price": 20.0, "return": 30.0, "volume": 0.5},   # thin volume
    ]

    def test_sql_screener(self):
        result = screening.screen_with_sql(self.ROWS, 100, 10, 1)
        self.assertEqual([m["symbol"] for m in result], ["SOFI", "AMD"])
        self.assertEqual(screening.screen_with_sql(self.ROWS, 5, 10, 1), [])

    def test_explain_screen_says_why_each_stock_was_left_out(self):
        reasons = screening.explain_screen(self.ROWS, 100, 10, 1)
        self.assertEqual(len(reasons), 3)
        by_symbol = {line.split(":")[0]: line for line in reasons}
        self.assertIn("price $150.00 is not under $100.00", by_symbol["PLTR"])
        self.assertIn("return +2.00% is not over 10%", by_symbol["SLOW"])
        self.assertIn("volume 0.5M is not over 1M", by_symbol["THIN"])
        self.assertNotIn("AMD", by_symbol)

    def test_unify_binds_variables(self):
        bindings = logic.unify(("price", "?S", "?P"), ("price", "AMD", 82.0), {})
        self.assertEqual(logic.walk("?S", bindings), "AMD")
        self.assertEqual(logic.walk("?P", bindings), 82.0)
        self.assertIsNone(logic.unify(("price", "AMD"), ("volume", "AMD"), {}))

    def test_solve_backtracks_over_all_facts(self):
        rules = ((("p", 1), ()), (("p", 2), ()), (("p", 3), ()))
        answers = {logic.walk("?X", s) for s in logic.solve((("p", "?X"),), {}, rules, count())}
        self.assertEqual(answers, {1, 2, 3})

    def test_buy_rule_needs_shortlist_uptrend_and_not_held(self):
        buys = logic.pick_buys(shortlisted=["A", "B", "C", "D"], uptrend=["A", "B", "C"], held=["B", "Z"])
        self.assertEqual(buys, ["A", "C"])   # B is held, D has no uptrend

    def test_signal_rules(self):
        stats = {"sma20": 110, "sma50": 100, "rsi14": 75, "pct_of_high": 99,
                 "volatility": 50, "max_drawdown": -25}
        self.assertEqual(logic.infer_signals("X", stats),
                         ["uptrend", "overbought", "near_high", "high_volatility", "deep_drawdown"])
        calm = {"sma20": 90, "sma50": 100, "rsi14": 25, "pct_of_high": 80,
                "volatility": 20, "max_drawdown": -5}
        self.assertEqual(logic.infer_signals("X", calm), ["downtrend", "oversold"])
        self.assertEqual(logic.infer_signals("X", {"sma20": None, "sma50": None, "rsi14": None}), [])
