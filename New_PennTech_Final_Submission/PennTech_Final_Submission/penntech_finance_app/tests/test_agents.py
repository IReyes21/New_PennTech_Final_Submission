"""Tests for the DSL Racket Builder agent (offline: the AI service is never called)."""
import os
import unittest
from unittest import mock

from penntech import agents, analyst
from penntech.racket_engine import check_dsl_text


class DslBuilderTests(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.dict(os.environ, {}, clear=False)
        patcher.start()
        os.environ.pop("ANTHROPIC_API_KEY", None)
        self.addCleanup(patcher.stop)

    def test_price_request(self):
        result = agents.build_dsl("What is the price of AAPL?")
        self.assertEqual(result["expression"], '(stock "AAPL")\n(price)')
        self.assertEqual(result["source"], "rules")

    def test_company_name_position_and_return(self):
        result = agents.build_dsl("How many Tesla shares do I own and what is the 30 day return?")
        self.assertEqual(result["expression"], '(stock "TSLA")\n(position)\n(return 30)')

    def test_profit_request_needs_no_stock(self):
        self.assertEqual(agents.build_dsl("Profit on $2,000 at 12%")["expression"], "(profit 2000 12%)")

    def test_other_return_period_is_explained(self):
        result = agents.build_dsl("What was the 90 day return of NVDA")
        self.assertIn("(return 30)", result["expression"])
        self.assertTrue(result["notes"])

    def test_every_generated_program_passes_the_safety_check(self):
        for text in ["price of AMD", "show me microsoft", "profit 500 at 5%", "do I hold SOFI"]:
            check_dsl_text(agents.build_dsl(text)["expression"])

    def test_bad_requests_are_rejected(self):
        for text in ["", "hello there", "x" * 501]:
            with self.assertRaises(ValueError):
                agents.build_dsl(text)

    def test_claude_output_is_checked_before_use(self):
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "k"}):
            with mock.patch.object(analyst, "ask_claude", return_value='(stock "MSFT")\n(price)'):
                self.assertEqual(agents.build_dsl("price of msft")["source"], "claude")
            with mock.patch.object(analyst, "ask_claude", return_value='(system "rm -rf /")'):
                result = agents.build_dsl("price of AAPL")
            self.assertEqual(result["source"], "rules")
            with mock.patch.object(analyst, "ask_claude", side_effect=analyst.AIError("down")):
                self.assertEqual(agents.build_dsl("price of AAPL")["source"], "rules")


class AgentApiTests(unittest.TestCase):
    def setUp(self):
        from penntech import app as webapp
        webapp.app.config["TESTING"] = True
        self.client = webapp.app.test_client()

    def test_endpoints(self):
        r = self.client.post("/api/agents/dsl-builder", json={"request": "price of AAPL"})
        self.assertEqual(r.status_code, 200)
        self.assertIn("(price)", r.get_json()["expression"])
        self.assertEqual(self.client.post("/api/agents/structure", json={"question": "org chart"}).status_code, 404)
        self.assertEqual(self.client.post("/api/agents/dsl-builder", json={"request": "hi"}).status_code, 400)
        self.assertEqual(self.client.post("/api/agents/dsl-builder", data="request=x").status_code, 400)
