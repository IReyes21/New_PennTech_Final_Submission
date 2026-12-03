"""DSL_2 engine: the screening-rules language.

racket/DSL_2.rkt is the main implementation (functional paradigm: conditions are
compiled into predicate functions, the environment is an immutable value, foldl
threads it through the program). Python sends live stock rows as a (data ...) form
followed by the analyst's program on stdin. If Racket is not installed, the Python
version below, written in the same functional style, answers instead.

Forms: (rule "name" CONDITION) (rules) (screen "name") (explain "AAPL" "name")
Conditions: (price-under N) (price-over N) (return-under N) (return-over N)
            (rsi-under N) (rsi-over N) (and C ...) (or C ...) (not C)
"""
import re
import shutil
import subprocess
from dataclasses import dataclass, replace
from functools import reduce

from penntech import config
from penntech.dsl import DSLSyntaxError, Symbol, parse, show, tokenize

SAFE_TEXT = re.compile(r'^[A-Za-z0-9 \t\r\n().%"+\-_]*$')

_FIELDS = {"price": 1, "return": 2, "rsi": 3}


def _leaf(field, compare):
    index = _FIELDS[field]
    return lambda n: (lambda row: compare(row[index], n))


_LEAVES = {
    "price-under": _leaf("price", lambda a, b: a < b), "price-over": _leaf("price", lambda a, b: a > b),
    "return-under": _leaf("return", lambda a, b: a < b), "return-over": _leaf("return", lambda a, b: a > b),
    "rsi-under": _leaf("rsi", lambda a, b: a < b), "rsi-over": _leaf("rsi", lambda a, b: a > b),
}


def _name(form):
    return form[0].name if isinstance(form, tuple) and form and isinstance(form[0], Symbol) else None


def compile_condition(cond):
    """Condition (data) -> predicate function on a row, or None if the condition is invalid."""
    name = _name(cond)
    args = cond[1:] if name else ()
    if name in _LEAVES and len(args) == 1 and isinstance(args[0], float):
        return _LEAVES[name](args[0])
    if name in ("and", "or") and args:
        predicates = tuple(map(compile_condition, args))
        if not all(predicates):
            return None
        combine = all if name == "and" else any
        return lambda row: combine(p(row) for p in predicates)
    if name == "not" and len(args) == 1:
        predicate = compile_condition(args[0])
        return predicate and (lambda row: not predicate(row))
    return None


def trace(cond, row, depth=0):
    """Lines saying which parts of a condition pass or fail for one stock."""
    pad = "  " * depth
    verdict = "pass" if compile_condition(cond)(row) else "FAIL"
    name = _name(cond)
    if name in ("and", "or"):
        return (f"{pad}{name} -> {verdict}",) + tuple(
            line for part in cond[1:] for line in trace(part, row, depth + 1))
    if name == "not":
        return (f"{pad}not -> {verdict}",) + trace(cond[1], row, depth + 1)
    return (f"{pad}{show(cond)} -> {verdict}",)


@dataclass(frozen=True)
class Env:
    data: tuple = ()
    rules: tuple = ()      # ((name, condition, predicate), ...)
    lines: tuple = ()


def _emit(env, *lines):
    return replace(env, lines=env.lines + tuple(lines))


def _rule(env, name):
    return next(((c, p) for n, c, p in env.rules if n == name), None)


def evaluate(env, form):
    name, args = _name(form), (form[1:] if _name(form) else ())
    if name == "data":
        return replace(env, data=tuple(args))
    if name == "rule" and len(args) == 2 and isinstance(args[0], str):
        predicate = compile_condition(args[1])
        if not predicate:
            return _emit(env, f'Error: rule "{args[0]}" has an invalid condition')
        kept = tuple(r for r in env.rules if r[0] != args[0])
        return replace(env, rules=kept + ((args[0], args[1], predicate),))
    if name == "rules" and not args:
        names = sorted(n for n, _, _ in env.rules)
        return _emit(env, "Rules: " + (", ".join(names) if names else "none defined"))
    if name == "screen" and len(args) == 1 and isinstance(args[0], str):
        rule = _rule(env, args[0])
        if rule is None:
            return _emit(env, f'Error: unknown rule "{args[0]}"')
        hits = [row[0] for row in env.data if rule[1](row)]
        return _emit(env, f"{args[0]}: " + (", ".join(hits) if hits else "no stock matches"))
    if name == "explain" and len(args) == 2 and all(isinstance(a, str) for a in args):
        rule, symbol = _rule(env, args[1]), args[0].upper()
        row = next((r for r in env.data if r[0] == symbol), None)
        if rule is None:
            return _emit(env, f'Error: unknown rule "{args[1]}"')
        if row is None:
            return _emit(env, f"Error: {symbol} is not in the data")
        return _emit(env, f"{symbol} vs {args[1]}: {'PASS' if rule[1](row) else 'FAIL'}", *trace(rule[0], row))
    return _emit(env, f"Error: unknown expression {show(form)}")


def run_python(program, rows):
    forms = ((Symbol("data"),) + tuple(tuple(r) for r in rows),) + parse(tokenize(program))
    return list(reduce(evaluate, forms, Env()).lines)


def check_text(program):
    """Reject text the engines should never see. Returns the parsed forms."""
    if not SAFE_TEXT.match(program):
        raise DSLSyntaxError("Program contains unsupported characters")
    forms = parse(tokenize(program))
    if any(_name(f) == "data" for f in forms):
        raise DSLSyntaxError("Programs cannot supply their own stock data")
    return forms


def racket_program(program, rows):
    data = " ".join(f'("{s}" {float(p)!r} {float(r)!r} {float(i)!r})' for s, p, r, i in rows)
    return f"(data {data})\n{program}\n"


def run_rules_engine(program, rows):
    """(output lines, engine). Racket when installed, otherwise the Python version."""
    racket = shutil.which("racket")
    if racket and config.RACKET_RULES_FILE.exists():
        try:
            done = subprocess.run([racket, str(config.RACKET_RULES_FILE), "--stdin"],
                                  input=racket_program(program, rows),
                                  capture_output=True, text=True, timeout=15)
            if done.returncode == 0:
                return done.stdout.splitlines(), "racket"
        except (OSError, subprocess.TimeoutExpired):
            pass
    return run_python(program, rows), "python-fallback"
