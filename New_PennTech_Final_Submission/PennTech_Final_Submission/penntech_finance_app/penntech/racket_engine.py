"""Racket engine: racket/DSL_1.rkt evaluates the same finance DSL.
Python sends live data as a (market ...) form and the account as a
(holdings ...) form, followed by the user's expression, on stdin.
If Racket is not installed, the Python evaluator in dsl.py answers instead.
"""
import re
import shutil
import subprocess

from penntech import config
from penntech.dsl import DSLSyntaxError, Symbol, parse, run_forms, tokenize


SAFE_DSL_TEXT = re.compile(r'^[A-Za-z0-9 \t\r\n().%"+\-_]*$')
RESERVED_FORMS = (Symbol("market"), Symbol("holdings"))


def check_dsl_text(expression):
    """Reject text the engines should never see. Returns the parsed forms."""
    if not SAFE_DSL_TEXT.match(expression):
        raise DSLSyntaxError("Expression contains unsupported characters")
    forms = parse(tokenize(expression))
    for form in forms:
        if isinstance(form, tuple) and form and form[0] in RESERVED_FORMS:
            raise DSLSyntaxError("Expressions cannot supply their own market or holdings data")
    return forms


def racket_program(expression, market, holdings):
    rows = " ".join(f'("{symbol}" {float(price)!r} {float(change)!r})' for symbol, price, change in market)
    held = " ".join(f'("{symbol}" {int(shares)})' for symbol, shares in holdings)
    return f"(market {rows})\n(holdings {held})\n{expression}\n"


def run_dsl_engine(expression, market, holdings=()):
    """(output lines, engine). Racket when installed, otherwise the Python evaluator."""
    racket = shutil.which("racket")
    if racket and config.RACKET_FILE.exists():
        try:
            done = subprocess.run([racket, str(config.RACKET_FILE), "--stdin"],
                                  input=racket_program(expression, market, holdings),
                                  capture_output=True, text=True, timeout=15)
            if done.returncode == 0:
                return done.stdout.splitlines(), "racket"
        except (OSError, subprocess.TimeoutExpired):
            pass
    return run_forms(parse(tokenize(expression)), market, holdings), "python-fallback"
