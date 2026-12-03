import sqlite3
import unittest

from run_declarative import connect, named_queries, run


class DeclarativeTests(unittest.TestCase):
    def setUp(self):
        self.conn = connect()

    def test_totals(self):
        self.assertEqual(run(self.conn, "totals"), [(8134.40, 7000.00, 1134.40)])

    def test_losers(self):
        self.assertEqual(run(self.conn, "losers"), [("AMD",)])

    def test_ranked(self):
        self.assertEqual([s for s, _ in run(self.conn, "ranked")], ["SOFI", "AAPL", "MSFT", "AMD"])

    def test_allocation_adds_to_100(self):
        rows = run(self.conn, "allocation")
        self.assertAlmostEqual(sum(p for _, p in rows), 100.0, delta=0.2)

    def test_database_rejects_bad_data(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute("INSERT INTO holdings VALUES ('BAD', 0, 1, 1)")

    def test_view_updates_when_data_changes(self):
        self.conn.execute("UPDATE holdings SET price = 100 WHERE symbol = 'AMD'")
        self.assertEqual(run(self.conn, "losers"), [])

    def test_all_named_queries_exist(self):
        self.assertEqual(set(named_queries()), {"totals", "losers", "ranked", "allocation"})


if __name__ == "__main__":
    unittest.main()
