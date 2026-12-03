"""Tests for analyst."""
import io
import json
import os
import unittest
import urllib.error
from unittest import mock

from penntech import analyst


class AIAnalystTests(unittest.TestCase):
    STATS = {"price": 100.0, "change_pct": 1.0, "period_return": 5.0}

    def test_rule_based_summary_is_always_available(self):
        text = analyst.rule_based_summary("X", self.STATS, ["uptrend"])
        self.assertIn("X is at $100.00", text)
        self.assertIn("uptrend", text)
        self.assertIn("not investment advice", text)

    def test_no_key_means_no_ai_call(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("ANTHROPIC_API_KEY", None)
            with mock.patch("urllib.request.urlopen") as opener:
                self.assertIsNone(analyst.ai_commentary("X", self.STATS, []))
                opener.assert_not_called()
            self.assertFalse(analyst.ai_enabled())

    def test_ai_commentary_parses_the_api_reply(self):
        body = json.dumps({"content": [{"type": "text", "text": "Looks steady."}]}).encode()
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "test-key"}):
            with mock.patch("urllib.request.urlopen", return_value=io.BytesIO(body)) as opener:
                opener.return_value.__enter__ = lambda self: self
                opener.return_value.__exit__ = lambda *a: False
                self.assertEqual(analyst.ai_commentary("X", self.STATS, ["uptrend"]), "Looks steady.")
                sent = opener.call_args[0][0]
        self.assertEqual(sent.get_header("X-api-key"), "test-key")
        self.assertIn("uptrend", sent.data.decode())

    def test_ai_failure_raises_a_generic_error(self):
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "secret-key"}):
            with mock.patch("urllib.request.urlopen", side_effect=urllib.error.URLError("boom secret-key")):
                with self.assertRaises(analyst.AIError) as ctx:
                    analyst.ai_commentary("X", self.STATS, [])
        self.assertNotIn("secret-key", str(ctx.exception))
