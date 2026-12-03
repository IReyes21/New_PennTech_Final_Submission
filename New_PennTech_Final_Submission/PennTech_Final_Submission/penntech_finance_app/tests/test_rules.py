"""Tests for DSL_2 (screening rules): the Python engine, the API and the builder agent.
The same expected outputs appear in the rackunit tests inside racket/DSL_2.rkt."""
import os
import unittest
from unittest import mock

from penntech import agents, analyst, rules_dsl
from penntech import app as webapp
from penntech.dsl import DSLSyntaxError
from tests.helpers import DatabaseTestCase

ROWS = [("AAPL", 255.42, 7.42, 62.0), ("AMD", 82.41, 14.2, 55.0),
        ("SOFI", 18.32, 21.7, 71.0), ("PLTR", 92.15, -3.0, 40.0)]
CHEAP = '(rule "cheap-momentum" (and (price-under 100) (return-over 10)))\n'


class RulesEngineTests(unittest.TestCase):
    def run_program(self, text):
        return rules_dsl.run_python(text, ROWS)

    def test_screen(self):
        self.assertEqual(self.run_program(CHEAP + '(screen "cheap-momentum")'), ["cheap-momentum: AMD, SOFI"])

    def test_no_match(self):
        self.assertEqual(self.run_program('(rule "oversold" (rsi-under 30))\n(screen "oversold")'),
                         ["oversold: no stock matches"])

    def test_not_and_or(self):
        self.assertEqual(self.run_program('(rule "x" (not (price-under 100)))\n(screen "x")'), ["x: AAPL"])
        self.assertEqual(self.run_program('(rule "y" (or (rsi-over 70) (price-over 200)))\n(screen "y")'),
                         ["y: AAPL, SOFI"])

    def test_explain_matches_racket_test_vector(self):
        self.assertEqual(self.run_program(CHEAP + '(explain "PLTR" "cheap-momentum")'),
                         ["PLTR vs cheap-momentum: FAIL", "and -> FAIL",
                          "  (price-under 100) -> pass", "  (return-over 10) -> FAIL"])

    def test_errors(self):
        self.assertEqual(self.run_program('(screen "missing")'), ['Error: unknown rule "missing"'])
        self.assertEqual(self.run_program('(rule "bad" (price-under "x"))'),
                         ['Error: rule "bad" has an invalid condition'])
        self.assertEqual(self.run_program("(rules)"), ["Rules: none defined"])
        self.assertEqual(self.run_program("(nonsense)"), ["Error: unknown expression (nonsense)"])
        self.assertEqual(self.run_program(CHEAP + '(explain "ZZZ" "cheap-momentum")'),
                         ["Error: ZZZ is not in the data"])

    def test_redefining_a_rule_replaces_it(self):
        out = self.run_program('(rule "r" (price-over 200))\n(rule "r" (price-under 50))\n(screen "r")\n(rules)')
        self.assertEqual(out, ["r: SOFI", "Rules: r"])

    def test_safety_checks(self):
        for bad in ['(rule "x" (price-under 1)); rm', "(data (\"X\" 1 1 1))", "(unbalanced"]:
            with self.assertRaises(DSLSyntaxError):
                rules_dsl.check_text(bad)
        self.assertTrue(rules_dsl.check_text(CHEAP))

    def test_racket_input_format(self):
        text = rules_dsl.racket_program('(rules)', [("AAPL", 255.42, 7.42, 62.0)])
        self.assertEqual(text, '(data ("AAPL" 255.42 7.42 62.0))\n(rules)\n')

    def test_racket_is_used_when_available_and_falls_back_when_not(self):
        done = mock.Mock(returncode=0, stdout="from racket\n")
        with mock.patch.object(rules_dsl.shutil, "which", return_value="/usr/bin/racket"), \
             mock.patch.object(rules_dsl.config.RACKET_RULES_FILE.__class__, "exists", return_value=True), \
             mock.patch.object(rules_dsl.subprocess, "run", return_value=done):
            self.assertEqual(rules_dsl.run_rules_engine("(rules)", ROWS), (["from racket"], "racket"))
        with mock.patch.object(rules_dsl.shutil, "which", return_value=None):
            self.assertEqual(rules_dsl.run_rules_engine("(rules)", ROWS)[1], "python-fallback")


class RulesApiTests(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        webapp.app.config["TESTING"] = True
        self.client = webapp.app.test_client()

    def test_screen_the_watchlist(self):
        with mock.patch.object(rules_dsl.shutil, "which", return_value=None):
            r = self.client.post("/api/rules", json={"program": '(rule "all" (price-over 0))\n(screen "all")'})
        body = r.get_json()
        self.assertEqual(r.status_code, 200)
        self.assertEqual(body["engine"], "python-fallback")
        self.assertIn("AAPL", body["result"])
        self.assertTrue(all(set(d) == {"symbol", "price", "return", "rsi"} for d in body["data"]))

    def test_validation(self):
        for payload in ({}, {"program": ""}, {"program": "x" * 1001}, {"program": '(rule "a" (price-under 1)); x'},
                        {"program": '(data ("A" 1 1 1))'}):
            self.assertEqual(self.client.post("/api/rules", json=payload).status_code, 400, payload)
        self.assertEqual(self.client.post("/api/rules", data="program=x").status_code, 400)


class ScreeningBuilderTests(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.dict(os.environ, {}, clear=False)
        patcher.start()
        os.environ.pop("ANTHROPIC_API_KEY", None)
        self.addCleanup(patcher.stop)

    def test_screening_requests_build_dsl_2(self):
        r = agents.build_dsl("Find stocks under $100 with return over 10%")
        self.assertEqual(r["dsl"], 2)
        self.assertEqual(r["expression"],
                         '(rule "my-rule" (and (price-under 100) (return-over 10)))\n(screen "my-rule")')
        rules_dsl.check_text(r["expression"])

    def test_oversold(self):
        self.assertEqual(agents.build_dsl("which stocks are oversold")["expression"],
                         '(rule "my-rule" (rsi-under 30))\n(screen "my-rule")')

    def test_other_requests_still_build_dsl_1(self):
        self.assertEqual(agents.build_dsl("What is the price of AAPL?")["dsl"], 1)
        self.assertEqual(agents.build_dsl("profit on $1000 at 15%")["dsl"], 1)

    def test_claude_output_for_dsl_2_is_checked(self):
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "k"}):
            with mock.patch.object(analyst, "ask_claude", return_value='(rule "a" (rsi-under 20))\n(screen "a")'):
                self.assertEqual(agents.build_dsl("find oversold stocks")["source"], "claude")
            with mock.patch.object(analyst, "ask_claude", return_value='(rule "a" (rsi-under 20)); evil'):
                self.assertEqual(agents.build_dsl("find oversold stocks")["source"], "rules")
