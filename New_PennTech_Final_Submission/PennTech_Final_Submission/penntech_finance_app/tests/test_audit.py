"""Paradigm audit evidence: the corrected functional code must behave exactly like the
original AI-generated code (preserved in audit/original/) on many inputs."""
import importlib.util
import random
import unittest
from pathlib import Path

from penntech import config, dsl, ledger

ORIGINAL = Path(config.BASE_DIR) / "audit" / "original"


def load(name):
    spec = importlib.util.spec_from_file_location(name, ORIGINAL / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


original_dsl = load("dsl_original")
original_ledger = load("ledger_positions_original")


def random_trades(rng):
    """A random but valid trade history (never sells more than is owned)."""
    owned, trades = {}, []
    for _ in range(rng.randint(0, 30)):
        symbol = rng.choice(["A", "B", "C"])
        if owned.get(symbol, 0) and rng.random() < 0.45:
            shares = rng.randint(1, owned[symbol])
            side = "SELL"
            owned[symbol] -= shares
        else:
            shares, side = rng.randint(1, 50), "BUY"
            owned[symbol] = owned.get(symbol, 0) + shares
        trades.append({"side": side, "symbol": symbol, "shares": shares,
                       "price": round(rng.uniform(1, 500), 2)})
    return trades


class LedgerAuditTests(unittest.TestCase):
    def test_corrected_replay_equals_original_on_random_histories(self):
        rng = random.Random(460)
        for _ in range(500):
            trades = random_trades(rng)
            new = ledger.positions_from_trades(trades, starting_cash=100_000.0)
            old = original_ledger.positions_from_trades(trades)
            self.assertEqual(list(new[0].items()), list(old[0].items()))   # same order too
            self.assertEqual(new[1:], old[1:])

    def test_input_trades_are_never_modified(self):
        trades = [{"side": "BUY", "symbol": "A", "shares": 3, "price": 2.0}]
        snapshot = [dict(t) for t in trades]
        ledger.positions_from_trades(trades)
        self.assertEqual(trades, snapshot)

    def test_apply_trade_returns_a_new_book(self):
        book = ledger.Book(cash=100.0)
        newer = ledger.apply_trade(book, {"side": "BUY", "symbol": "A", "shares": 1, "price": 10.0})
        self.assertEqual((book.positions, book.cash), ((), 100.0))
        self.assertEqual((newer.positions, newer.cash), ((("A", 1, 10.0),), 90.0))

    def test_book_is_frozen(self):
        with self.assertRaises(Exception):
            ledger.Book().cash = 5.0

    def test_sql_view_agrees_with_the_function(self):
        """Cross-paradigm check: the declarative SQL view and the functional replay agree."""
        import sqlite3
        trades = random_trades(random.Random(7))
        conn = sqlite3.connect(":memory:")
        conn.executescript(config.read_sql("schema.sql"))
        conn.executemany("INSERT INTO trades(ts, symbol, side, shares, price) VALUES ('t', ?, ?, ?, ?)",
                         [(t["symbol"], t["side"], t["shares"], t["price"]) for t in trades])
        sql_shares = {s: n for s, n in conn.execute("SELECT symbol, shares FROM net_positions") if n}
        fn_shares = {s: n for s, (n, _) in ledger.positions_from_trades(trades)[0].items()}
        self.assertEqual(sql_shares, fn_shares)


class DslAuditTests(unittest.TestCase):
    SAMPLES = ['(stock "AAPL") (price)', "(profit 1000 15%)", '(stock "")', "", "   ", "(((())))",
               '(a (b c) "d e" 3.5 -2) (f)', '(price', ")", '"unterminated', '(stock "A")  \n (return 30)',
               "()()()", '(x "")']

    def test_tokenize_and_parse_equal_original(self):
        for text in self.SAMPLES:
            try:
                old = original_dsl.parse(original_dsl.tokenize(text))
            except original_dsl.DSLSyntaxError as exc:
                with self.assertRaises(dsl.DSLSyntaxError, msg=text) as ctx:
                    dsl.parse(dsl.tokenize(text))
                self.assertEqual(str(ctx.exception), str(exc), text)
            else:
                new = dsl.parse(dsl.tokenize(text))
                self.assertEqual(repr(new).replace("dsl.", ""), repr(old).replace("dsl_original.", ""), text)

    def test_random_programs_run_identically(self):
        rng = random.Random(1)
        market = (("AAPL", 255.42, 7.42), ("AMD", 82.41, 14.2))
        pieces = ['(stock "AAPL")', '(stock "AMD")', "(price)", "(position)", "(return 30)", "(return 7)",
                  "(profit 1000 15%)", "(profit 50 2.5)", "(bogus)", "(price 1)"]
        for _ in range(300):
            text = " ".join(rng.choice(pieces) for _ in range(rng.randint(1, 8)))
            self.assertEqual(dsl.run_dsl(text, market, (("AAPL", 3),)),
                             original_dsl.run_dsl(text, market, (("AAPL", 3),)))

    def test_deep_nesting_is_a_clean_error_not_a_crash(self):
        with self.assertRaises(dsl.DSLSyntaxError):
            dsl.parse(dsl.tokenize("(" * 600 + ")" * 600))
        self.assertTrue(dsl.parse(dsl.tokenize("(" * 100 + ")" * 100)))

    def test_functions_do_not_modify_their_input(self):
        tokens = dsl.tokenize('(stock "A") (price)')
        before = tuple(tokens)
        dsl.parse(tokens)
        self.assertEqual(tokens, before)
