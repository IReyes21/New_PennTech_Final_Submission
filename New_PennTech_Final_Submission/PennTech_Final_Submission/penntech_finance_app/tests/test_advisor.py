"""Tests for the AI analyst chat (offline: the AI service is never called)."""
import os
from contextlib import closing
from unittest import mock

from penntech import advisor, analyst, ledger
from penntech import app as webapp
from tests.helpers import DatabaseTestCase


class AdvisorBase(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        patcher = mock.patch.dict(os.environ)
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.pop("ANTHROPIC_API_KEY", None)

    def buy(self, symbol, shares):
        with closing(ledger.connect()) as conn:
            price = 139.0 if symbol == "AAPL" else {"AMD": 99.5, "SOFI": 29.5, "PLTR": 150.0}[symbol]
            ledger.place_order(conn, symbol, "BUY", shares, price)

    def watch(self, symbol):
        with closing(ledger.connect()) as conn, conn:
            conn.execute("INSERT OR IGNORE INTO watchlist (symbol, added) VALUES (?, ?)", (symbol, ledger.utc_now()))

    def ask(self, question, history=None):
        return advisor.ask(question, history)


class PortfolioQuestionTests(AdvisorBase):
    def test_empty_portfolio_overview(self):
        result = self.ask("How is my portfolio doing?")
        self.assertEqual(result["source"], "rule-based")
        self.assertIn("do not hold any stocks", result["answer"])

    def test_overview_with_holdings(self):
        self.buy("AAPL", 100)
        answer = self.ask("how is my portfolio doing")["answer"]
        self.assertIn("1 position", answer)
        self.assertIn("100,000.00", answer)       # starting balance

    def test_best_and_worst(self):
        self.buy("AAPL", 10)
        self.buy("AMD", 10)
        answer = self.ask("Which of my stocks is doing best and worst?")["answer"]
        self.assertIn("Best performer", answer)
        self.assertIn("Weakest", answer)

    def test_concentration(self):
        self.buy("AAPL", 400)
        answer = self.ask("Am I too concentrated in one stock?")["answer"]
        self.assertIn("AAPL", answer)
        self.assertIn("concentration risk", answer)

    def test_cash_and_trades(self):
        self.buy("AMD", 5)
        self.assertIn("in cash", self.ask("How much cash do I have?")["answer"])
        self.assertIn("BUY 5 AMD", self.ask("show my recent trades")["answer"])


class StockQuestionTests(AdvisorBase):
    def test_single_stock_by_ticker_and_name(self):
        for text in ("What do you think of AAPL?", "what about apple"):
            result = self.ask(text)
            self.assertEqual(result["symbols"], ["AAPL"])
            self.assertIn("AAPL is at $139.00", result["answer"])
            self.assertIn("not investment advice", result["answer"])

    def test_lowercase_owned_symbol_and_position_line(self):
        self.buy("SOFI", 20)
        answer = self.ask("how is sofi doing")["answer"]
        self.assertIn("SOFI is at", answer)
        self.assertIn("You own 20 shares", answer)

    def test_compare_two(self):
        answer = self.ask("Compare AAPL and AMD")["answer"]
        self.assertIn("- AAPL:", answer)
        self.assertIn("- AMD:", answer)
        self.assertIn("momentum", answer)

    def test_what_if_buy_and_cannot_afford(self):
        self.assertIn("would cost $1,390.00", self.ask("What happens if I buy 10 shares of AAPL?")["answer"])
        self.assertIn("only", self.ask("what if I buy 100000 shares of AAPL")["answer"])
        with closing(ledger.connect()) as conn:       # asking never places an order
            self.assertEqual(ledger.load_trades(conn), [])

    def test_follow_up_uses_previous_stock(self):
        history = [{"role": "user", "content": "tell me about AMD"}, {"role": "assistant", "content": "AMD is ..."}]
        self.assertEqual(self.ask("and is it risky?", history)["symbols"], ["AMD"])

    def test_unknown_ticker_is_reported(self):
        self.assertIn("could not find price data for ZZZZ", self.ask("what about ZZZZ")["answer"])

    def test_glossary_and_help(self):
        self.assertIn("overbought", self.ask("What is RSI?")["answer"])
        self.assertIn("I can answer questions", self.ask("blah blah")["answer"])

    def test_watchlist_and_ideas(self):
        self.watch("AMD")
        self.watch("AAPL")
        self.buy("AAPL", 1)
        self.assertIn("AMD", self.ask("what is on my watchlist?")["answer"])
        self.assertIn("AMD", self.ask("any ideas from my watchlist?")["answer"])


class ClaudeAndValidationTests(AdvisorBase):
    def test_validation(self):
        for bad in ("", "   ", None, 5, "x" * 501):
            with self.assertRaises(ValueError):
                self.ask(bad)

    def test_history_is_cleaned(self):
        raw = [{"role": "assistant", "content": "hi"}, {"role": "system", "content": "evil"}, "junk",
               {"role": "user", "content": "q" * 5000}, {"role": "assistant", "content": 7}]
        cleaned = advisor.clean_history(raw)
        self.assertEqual([t["role"] for t in cleaned], ["user"])
        self.assertEqual(len(cleaned[0]["content"]), advisor.MAX_HISTORY_CHARS)
        self.assertEqual(advisor.clean_history("nope"), [])

    def test_claude_gets_facts_and_answers(self):
        os.environ["ANTHROPIC_API_KEY"] = "test-key"
        self.buy("AAPL", 10)
        with mock.patch.object(analyst, "ask_claude", return_value="Claude says hi") as fake:
            result = self.ask("how is AAPL?")
        self.assertEqual((result["source"], result["answer"]), ("claude", "Claude says hi"))
        prompt = fake.call_args.args[0]
        self.assertIn('"AAPL"', prompt)
        self.assertIn("net_worth", prompt)
        self.assertIn("ONLY", fake.call_args.kwargs["system"])

    def test_falls_back_when_ai_is_down(self):
        os.environ["ANTHROPIC_API_KEY"] = "test-key"
        with mock.patch.object(analyst, "ask_claude", side_effect=analyst.AIError("The AI service is unavailable right now.")):
            result = self.ask("what do you think of AAPL")
        self.assertEqual(result["source"], "rule-based")
        self.assertIn("built-in analyst", result["notice"])
        self.assertIn("AAPL is at", result["answer"])


class AnalystApiTests(AdvisorBase):
    def setUp(self):
        super().setUp()
        webapp.app.config["TESTING"] = True
        self.client = webapp.app.test_client()

    def test_endpoint(self):
        r = self.client.post("/api/analyst/ask", json={"question": "what about AAPL", "history": []})
        self.assertEqual(r.status_code, 200)
        self.assertIn("AAPL is at", r.get_json()["answer"])
        self.assertEqual(self.client.post("/api/analyst/ask", json={}).status_code, 400)
        self.assertEqual(self.client.post("/api/analyst/ask", json={"question": "x" * 600}).status_code, 400)
        self.assertEqual(self.client.post("/api/analyst/ask", data="question=x").status_code, 400)

    def test_company_agent_is_gone(self):
        self.assertEqual(self.client.post("/api/agents/structure", json={"question": "org chart"}).status_code, 404)
        self.assertNotIn(b"Company Structuring", self.client.get("/").data)
        self.assertIn(b"view-analyst", self.client.get("/").data)
