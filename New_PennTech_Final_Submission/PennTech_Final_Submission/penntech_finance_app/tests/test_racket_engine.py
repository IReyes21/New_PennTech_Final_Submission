"""Tests for racket engine."""
import shutil
import subprocess
import unittest
from unittest import mock

from penntech import config, dsl, racket_engine


class RacketEngineTests(unittest.TestCase):
    MARKET = [("AAPL", 139.0, 12.5)]

    def test_racket_file_exists_and_has_the_new_forms(self):
        text = config.RACKET_FILE.read_text()
        for needle in ("(struct context (symbol market holdings lines))", "'holdings", "'position", "'market"):
            self.assertIn(needle, text)

    def test_program_sent_to_racket(self):
        program = racket_engine.racket_program('(stock "AAPL") (position)', self.MARKET, [("AAPL", 3)])
        self.assertEqual(program, '(market ("AAPL" 139.0 12.5))\n(holdings ("AAPL" 3))\n(stock "AAPL") (position)\n')

    def test_racket_is_used_when_installed(self):
        fake = subprocess.CompletedProcess([], 0, stdout="AAPL Position: 3 shares = $417.00\n", stderr="")
        with mock.patch.object(shutil, "which", return_value="/usr/bin/racket"), \
             mock.patch.object(subprocess, "run", return_value=fake) as run:
            lines, engine = racket_engine.run_dsl_engine('(stock "AAPL") (position)', self.MARKET, [("AAPL", 3)])
        self.assertEqual((lines, engine), (["AAPL Position: 3 shares = $417.00"], "racket"))
        args, kwargs = run.call_args
        self.assertEqual(args[0][1:], [str(config.RACKET_FILE), "--stdin"])
        self.assertIn('(holdings ("AAPL" 3))', kwargs["input"])

    def test_python_fallback_when_racket_missing_or_failing(self):
        with mock.patch.object(shutil, "which", return_value=None):
            lines, engine = racket_engine.run_dsl_engine('(stock "AAPL") (price)', self.MARKET)
        self.assertEqual((lines, engine), (["AAPL Price: $139.00"], "python-fallback"))
        broken = subprocess.CompletedProcess([], 1, stdout="", stderr="boom")
        with mock.patch.object(shutil, "which", return_value="/usr/bin/racket"), \
             mock.patch.object(subprocess, "run", return_value=broken):
            self.assertEqual(racket_engine.run_dsl_engine("(price)", self.MARKET)[1], "python-fallback")

    @unittest.skipUnless(shutil.which("racket"), "Racket is not installed")
    def test_real_racket_matches_python(self):
        text = '(stock "AAPL") (price) (position) (return 30) (profit 1000 15%)'
        expected = dsl.run_dsl(text, self.MARKET, [("AAPL", 3)])
        lines, engine = racket_engine.run_dsl_engine(text, self.MARKET, [("AAPL", 3)])
        self.assertEqual(engine, "racket")
        self.assertEqual(lines, expected)

    def test_text_checks(self):
        racket_engine.check_dsl_text('(stock "AAPL") (price)')
        for bad in ('(price) ; comment', "(price) #lang", "(market (\"X\" 1 1))", '(holdings ("X" 1))',
                    "(price", "'(a b)", "(price) |x|"):
            with self.assertRaises(dsl.DSLSyntaxError, msg=bad):
                racket_engine.check_dsl_text(bad)
