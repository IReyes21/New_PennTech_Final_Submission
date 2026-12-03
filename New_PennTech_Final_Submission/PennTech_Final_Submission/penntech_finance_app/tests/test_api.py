"""Tests for api."""
import os
import sqlite3
import urllib.error
from types import SimpleNamespace
from unittest import mock

from penntech import config, ledger, market
from penntech import app as webapp
from tests.helpers import DatabaseTestCase, FAKE_DATA, STALE


class ApiTests(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        webapp.app.config["TESTING"] = True
        self.client = webapp.app.test_client()
        patcher = mock.patch.dict(os.environ)
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.pop("ANTHROPIC_API_KEY", None)

    # --- pages / platform
    def test_page_and_security_headers(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"PennTech", response.data)
        self.assertIn(b"Isaac Reyes", response.data)
        self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(response.headers["X-Frame-Options"], "DENY")
        self.assertIn("default-src 'self'", response.headers["Content-Security-Policy"])

    def test_owner_name_is_html_escaped(self):
        with mock.patch.object(config, "OWNER", "<script>x</script>"):
            body = self.client.get("/").get_data(as_text=True)
        self.assertNotIn("<script>x</script>", body)

    def test_health(self):
        body = self.client.get("/health").get_json()
        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["database"], "ok")
        self.assertEqual(body["ai"], "rule-based")
        self.assertEqual(set(body["engines"]), {"java", "racket", "sql"})
        self.assertTrue(body["engines"]["sql"].startswith("sqlite"))

    def test_health_reports_database_failure(self):
        with mock.patch.object(ledger, "connect", side_effect=sqlite3.OperationalError("disk")):
            response = self.client.get("/health")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.get_json()["status"], "degraded")

    # --- search + chart + analysis
    def test_search_endpoint(self):
        with mock.patch.object(market, "yf", SimpleNamespace()):
            results = self.client.get("/api/search?q=aapl").get_json()["results"]
        self.assertEqual(results[0]["symbol"], "AAPL")

    def test_chart_endpoint(self):
        body = self.client.get("/api/chart/aapl?range=1Y").get_json()
        self.assertEqual(body["symbol"], "AAPL")
        self.assertEqual(body["range"], "1Y")
        self.assertEqual(body["stats"]["price"], 139.0)
        self.assertEqual(len(body["dates"]), len(body["closes"]))

    def test_chart_endpoint_errors(self):
        self.assertEqual(self.client.get("/api/chart/AAPL?range=10Y").status_code, 400)
        self.assertEqual(self.client.get("/api/chart/A;B").status_code, 400)
        self.assertEqual(self.client.get("/api/chart/ZZZZ").status_code, 502)

    def test_analysis_without_ai_key(self):
        body = self.client.get("/api/analysis/AAPL").get_json()
        self.assertIn("AAPL is at $139.00", body["summary"])
        self.assertFalse(body["ai"]["enabled"])
        self.assertIsNone(body["ai"]["text"])
        self.assertTrue(all({"id", "label", "tone", "text"} <= set(s) for s in body["signals"]))

    def test_analysis_falls_back_when_ai_fails(self):
        os.environ["ANTHROPIC_API_KEY"] = "k"
        with mock.patch("urllib.request.urlopen", side_effect=urllib.error.URLError("down")):
            body = self.client.get("/api/analysis/AAPL").get_json()
        self.assertTrue(body["ai"]["enabled"])
        self.assertIsNone(body["ai"]["text"])
        self.assertIn("unavailable", body["ai"]["error"])
        self.assertIn("AAPL is at", body["summary"])

    # --- watchlist
    def test_watchlist_add_remove(self):
        rows = self.client.get("/api/watchlist").get_json()["rows"]
        by_symbol = {r["symbol"]: r for r in rows}
        self.assertEqual(by_symbol["AAPL"]["price"], 139.0)
        self.assertIsNone(by_symbol["MSFT"]["price"])            # fake provider has no MSFT
        self.assertEqual(self.client.delete("/api/watchlist/PLTR").status_code, 200)
        symbols = [r["symbol"] for r in self.client.get("/api/watchlist").get_json()["rows"]]
        self.assertNotIn("PLTR", symbols)
        self.assertEqual(self.client.post("/api/watchlist", json={"symbol": "pltr"}).status_code, 200)
        self.assertEqual(self.client.post("/api/watchlist", json={"symbol": "pltr"}).status_code, 200)
        symbols = [r["symbol"] for r in self.client.get("/api/watchlist").get_json()["rows"]]
        self.assertEqual(symbols.count("PLTR"), 1)

    def test_watchlist_rejects_bad_and_unknown_symbols(self):
        self.assertEqual(self.client.post("/api/watchlist", json={"symbol": "A;B"}).status_code, 400)
        self.assertEqual(self.client.post("/api/watchlist", json={"symbol": "ZZZZ"}).status_code, 404)
        self.assertEqual(self.client.post("/api/watchlist", json={}).status_code, 400)

    def test_watchlist_size_limit(self):
        with mock.patch.object(config, "MAX_WATCHLIST", 6):
            self.assertEqual(self.client.post("/api/watchlist", json={"symbol": "AAPL"}).status_code, 200)
            self.assertEqual(self.client.delete("/api/watchlist/PLTR").status_code, 200)
            self.assertEqual(self.client.post("/api/watchlist", json={"symbol": "PLTR"}).status_code, 200)
            FAKE_DATA["EXTRA"] = FAKE_DATA["AAPL"]
            self.addCleanup(FAKE_DATA.pop, "EXTRA", None)
            self.assertEqual(self.client.post("/api/watchlist", json={"symbol": "EXTRA"}).status_code, 400)

    # --- trading
    def test_trading_flow_updates_portfolio(self):
        empty = self.client.get("/api/portfolio").get_json()
        self.assertEqual(empty["net_worth"], config.STARTING_CASH)
        self.assertEqual(empty["positions"], [])

        buy = self.client.post("/api/trade", json={"symbol": "aapl", "side": "BUY", "shares": 10})
        self.assertEqual(buy.status_code, 200)
        self.assertEqual(buy.get_json()["trade"]["price"], 139.0)
        p = self.client.get("/api/portfolio").get_json()
        self.assertEqual(p["cash"], config.STARTING_CASH - 1390)
        self.assertEqual(p["positions"][0]["shares"], 10)
        self.assertEqual(p["positions"][0]["avg_cost"], 139.0)
        self.assertEqual(p["net_worth"], config.STARTING_CASH)               # bought at market value

        sell = self.client.post("/api/trade", json={"symbol": "AAPL", "side": "SELL", "shares": 4})
        self.assertEqual(sell.status_code, 200)
        p = self.client.get("/api/portfolio").get_json()
        self.assertEqual(p["positions"][0]["shares"], 6)
        self.assertEqual(p["trade_count"], 2)
        self.assertEqual(p["trades"][0]["side"], "SELL")                 # newest first
        self.assertIn(p["engine"], ("java", "python-fallback"))
        activity = {row["symbol"]: row for row in p["activity"]}         # from the SQL view
        self.assertEqual((activity["AAPL"]["shares"], activity["AAPL"]["orders"]), (6, 2))

    def test_trade_validation(self):
        for body in ({"symbol": "AAPL", "side": "BUY", "shares": 0},
                     {"symbol": "AAPL", "side": "BUY", "shares": "x"},
                     {"symbol": "AAPL", "side": "SELL", "shares": 1},     # nothing held
                     {"symbol": "AAPL", "side": "BUY", "shares": 100000}, # not enough cash
                     {"symbol": "A;B", "side": "BUY", "shares": 1},
                     {"side": "BUY", "shares": 1}):
            response = self.client.post("/api/trade", json=body)
            self.assertEqual(response.status_code, 400, body)
            self.assertIn("error", response.get_json())
        self.assertEqual(self.client.post("/api/trade", json={"symbol": "ZZZZ", "side": "BUY", "shares": 1}).status_code, 502)
        self.assertEqual(self.client.get("/api/portfolio").get_json()["trade_count"], 0)

    def test_orders_are_paused_when_price_is_stale(self):
        STALE.add("AAPL")
        response = self.client.post("/api/trade", json={"symbol": "AAPL", "side": "BUY", "shares": 1})
        self.assertEqual(response.status_code, 503)

    def test_form_posts_without_json_are_ignored(self):
        response = self.client.post("/api/trade", data={"symbol": "AAPL", "side": "BUY", "shares": "1"})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.client.get("/api/portfolio").get_json()["trade_count"], 0)

    def test_demo_portfolio(self):
        response = self.client.post("/api/demo-portfolio")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([t["symbol"] for t in response.get_json()["trades"]], ["AAPL"])  # fake data has only AAPL
        self.assertEqual(self.client.post("/api/demo-portfolio").status_code, 409)

    # --- screener / workflow / console
    def test_screener_uses_the_saved_watchlist(self):
        rows = self.client.get("/api/screener").get_json()
        self.assertEqual({row["symbol"] for row in rows}, {"AMD", "SOFI"})
        self.assertEqual(self.client.get("/api/screener?price_max=5").get_json(), [])
        self.assertEqual(self.client.get("/api/screener?price_max=abc").status_code, 400)

    def test_workflow_route(self):
        body = self.client.post("/api/workflow", json={"budget": 1000}).get_json()
        self.assertEqual(len(body["stages"]), 5)
        self.assertEqual(set(body["buys"]), {"AMD", "SOFI"})

    def test_workflow_skips_stocks_already_in_the_account(self):
        self.client.post("/api/trade", json={"symbol": "AMD", "side": "BUY", "shares": 1})
        body = self.client.post("/api/workflow", json={"budget": 1000}).get_json()
        self.assertEqual(body["buys"], ["SOFI"])

    def test_workflow_validates_input(self):
        for bad in ({"budget": "abc"}, {"budget": -5}, {"budget": 0}, {"budget": "nan"},
                    {"budget": 100, "price_max": "inf"}, {"budget": 1e12}):
            self.assertEqual(self.client.post("/api/workflow", json=bad).status_code, 400, bad)

    def test_dsl(self):
        self.client.post("/api/trade", json={"symbol": "AAPL", "side": "BUY", "shares": 3})
        response = self.client.post("/api/dsl", json={
            "expression": '(stock "AAPL") (price) (position) (return 30) (profit 1000 15%)'})
        body = response.get_json()
        self.assertIn(body["engine"], ("racket", "python-fallback"))
        lines = body["result"].splitlines()
        self.assertEqual(lines[0], "AAPL Price: $139.00")
        self.assertEqual(lines[1], "AAPL Position: 3 shares = $417.00")
        self.assertTrue(lines[2].startswith("30-Day Return: +"))
        self.assertEqual(lines[3], "Profit on $1000.00 at 15.00%: $1150.00")

    def test_dsl_rejects_bad_input(self):
        for body in ({"expression": "  "}, {"expression": "(price"}, {"expression": '(stock "A;B")'},
                     {"expression": "(price)" * 200}, {"expression": 5},
                     {"expression": '(market ("AAPL" 1 1)) (price)'}, {"expression": "(price) ; x"}):
            self.assertEqual(self.client.post("/api/dsl", json=body).status_code, 400, body)

    def test_analyze_endpoint(self):
        body = self.client.post("/api/analyze", json={"symbol": "aapl"}).get_json()
        self.assertEqual((body["symbol"], body["price"], body["average_5"], body["average_20"]),
                         ("AAPL", 139.0, 137.0, 129.5))
        self.assertEqual(self.client.post("/api/analyze", json={"symbol": "A;B"}).status_code, 400)
        self.assertEqual(self.client.post("/api/analyze", json={"symbol": "ZZZZ"}).status_code, 502)

    def test_page_assets_are_served_and_csp_blocks_inline_scripts(self):
        page = self.client.get("/")
        self.assertIn(b"/static/app.js", page.data)
        self.assertNotIn(b"__OWNER__", page.data)
        csp = page.headers["Content-Security-Policy"]
        self.assertIn("script-src 'self';", csp)
        self.assertNotIn("unsafe-inline'; img", csp.split("style-src")[0])
        for path in ("/static/app.js", "/static/style.css"):
            self.assertEqual(self.client.get(path).status_code, 200)
