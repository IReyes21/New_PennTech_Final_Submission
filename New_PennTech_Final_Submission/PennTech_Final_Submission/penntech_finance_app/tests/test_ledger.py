"""Tests for ledger."""
import unittest

from penntech import config, ledger
from tests.helpers import DatabaseTestCase


class LedgerMathTests(unittest.TestCase):
    def trade(self, side, symbol, shares, price):
        return {"side": side, "symbol": symbol, "shares": shares, "price": price}

    def test_buy_then_partial_sell_uses_average_cost(self):
        trades = [self.trade("BUY", "A", 10, 10.0), self.trade("BUY", "A", 10, 20.0),
                  self.trade("SELL", "A", 5, 30.0)]
        positions, cash, realized = ledger.positions_from_trades(trades)
        self.assertEqual(positions, {"A": (15, 15.0)})
        self.assertEqual(realized, 75.0)                                   # (30-15)*5
        self.assertEqual(cash, config.STARTING_CASH - 100 - 200 + 150)

    def test_fully_closed_position_disappears(self):
        positions, _, realized = ledger.positions_from_trades(
            [self.trade("BUY", "A", 2, 5.0), self.trade("SELL", "A", 2, 6.0)])
        self.assertEqual(positions, {})
        self.assertEqual(realized, 2.0)

    def test_inconsistent_history_is_rejected(self):
        with self.assertRaises(ValueError):
            ledger.positions_from_trades([self.trade("SELL", "A", 1, 5.0)])


class DatabaseTests(DatabaseTestCase):
    def test_first_run_seeds_default_watchlist_once(self):
        conn = ledger.connect()
        self.assertEqual(ledger.get_watchlist(conn), ledger.DEFAULT_WATCHLIST)
        with conn:
            conn.execute("DELETE FROM watchlist")
        conn.close()
        ledger._ready.clear()                      # simulate an app restart
        conn = ledger.connect()
        self.assertEqual(ledger.get_watchlist(conn), [])   # emptied list stays empty
        conn.close()

    def test_orders_are_validated_and_recorded(self):
        conn = ledger.connect()
        trade = ledger.place_order(conn, "aapl", "buy", "10", 100.0)
        self.assertEqual((trade["symbol"], trade["side"], trade["shares"]), ("AAPL", "BUY", 10))
        positions, cash, _ = ledger.positions_from_trades(ledger.load_trades(conn))
        self.assertEqual(positions["AAPL"], (10, 100.0))
        self.assertEqual(cash, config.STARTING_CASH - 1000)
        for args in [("AAPL", "HOLD", 1, 1.0), ("AAPL", "BUY", 0, 1.0), ("AAPL", "BUY", 1.5, 1.0),
                     ("AAPL", "BUY", "abc", 1.0), ("AAPL", "BUY", float("nan"), 1.0),
                     ("AAPL", "BUY", 1, 0), ("AAPL", "BUY", 1, float("inf")),
                     ("AAPL", "SELL", 11, 1.0), ("A;B", "BUY", 1, 1.0),
                     ("AAPL", "BUY", 10_000, 100.0)]:
            with self.assertRaises(ValueError, msg=str(args)):
                ledger.place_order(conn, *args)
        self.assertEqual(len(ledger.load_trades(conn)), 1)   # rejected orders leave no trace
        conn.close()

    def test_database_rejects_bad_rows_even_if_code_is_bypassed(self):
        conn = ledger.connect()
        with self.assertRaises(Exception):
            conn.execute("INSERT INTO trades (ts, symbol, side, shares, price) VALUES ('t','A','HOLD',1,1)")
        conn.close()
