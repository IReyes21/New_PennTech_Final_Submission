"""Declarative paradigm (logic rules): a tiny Prolog-style engine (facts, rules,
unification, backtracking). It decides the buy signals and the analyst's
technical signals.
"""
from itertools import count


def is_var(term):
    return isinstance(term, str) and term.startswith("?")


def walk(term, bindings):
    while is_var(term) and term in bindings:
        term = bindings[term]
    return term


def unify(a, b, bindings):
    """Make two terms equal by binding variables; returns new bindings or None."""
    a, b = walk(a, bindings), walk(b, bindings)
    if a == b:
        return bindings
    if is_var(a):
        return {**bindings, a: b}
    if is_var(b):
        return {**bindings, b: a}
    if isinstance(a, tuple) and isinstance(b, tuple) and len(a) == len(b):
        for left, right in zip(a, b):
            bindings = unify(left, right, bindings)
            if bindings is None:
                return None
        return bindings
    return None


def rename(term, n):
    """Give a rule fresh variable names each time it is used."""
    if is_var(term):
        return f"{term}#{n}"
    if isinstance(term, tuple):
        return tuple(rename(part, n) for part in term)
    return term


COMPARISONS = {"<": lambda a, b: a < b, ">": lambda a, b: a > b}


def solve(goals, bindings, rules, ids):
    """Yield every set of bindings that makes all the goals true."""
    if not goals:
        yield bindings
        return
    goal, rest = goals[0], goals[1:]
    if goal[0] == "not":
        # negation as failure: true when the inner goal cannot be proven
        if next(solve((goal[1],), bindings, rules, ids), None) is None:
            yield from solve(rest, bindings, rules, ids)
        return
    if goal[0] in COMPARISONS:
        left, right = (walk(part, bindings) for part in goal[1:])
        if not is_var(left) and not is_var(right) and COMPARISONS[goal[0]](left, right):
            yield from solve(rest, bindings, rules, ids)
        return
    for head, body in rules:
        n = next(ids)
        head, body = rename(head, n), tuple(rename(g, n) for g in body)
        attempt = unify(goal, head, bindings)
        if attempt is not None:
            yield from solve(body + rest, attempt, rules, ids)


# The decision rule, written as data:   buy(S) :- shortlisted(S), uptrend(S), not held(S).
BUY_RULES = (
    (("buy", "?S"),
     (("shortlisted", "?S"), ("uptrend", "?S"), ("not", ("held", "?S")))),
)


def pick_buys(shortlisted, uptrend, held):
    """Ask the logic engine which shortlisted symbols to buy (inputs are symbol lists)."""
    facts = tuple(
        ((name, symbol), ())
        for name, symbols in (("shortlisted", shortlisted), ("uptrend", uptrend), ("held", held))
        for symbol in symbols
    )
    answers = solve((("buy", "?X"),), {}, facts + BUY_RULES, count())
    chosen = {walk("?X", answer) for answer in answers}
    return [symbol for symbol in shortlisted if symbol in chosen]


# Technical signals for the AI analyst, again as rules over facts.
SIGNAL_RULES = (
    (("uptrend", "?S"), (("sma20", "?S", "?A"), ("sma50", "?S", "?B"), (">", "?A", "?B"))),
    (("downtrend", "?S"), (("sma20", "?S", "?A"), ("sma50", "?S", "?B"), ("<", "?A", "?B"))),
    (("oversold", "?S"), (("rsi", "?S", "?R"), ("<", "?R", 30))),
    (("overbought", "?S"), (("rsi", "?S", "?R"), (">", "?R", 70))),
    (("near_high", "?S"), (("pct_of_high", "?S", "?P"), (">", "?P", 97))),
    (("high_volatility", "?S"), (("volatility", "?S", "?V"), (">", "?V", 45))),
    (("deep_drawdown", "?S"), (("drawdown", "?S", "?D"), ("<", "?D", -20))),
)
SIGNAL_TEXT = {
    "uptrend": "The 20-day average is above the 50-day average, which points to an uptrend.",
    "downtrend": "The 20-day average is below the 50-day average, which points to a downtrend.",
    "oversold": "RSI is below 30, which traders often read as oversold.",
    "overbought": "RSI is above 70, which traders often read as overbought.",
    "near_high": "The price is within 3% of its high for this period.",
    "high_volatility": "Volatility is above 45% a year, so expect large swings.",
    "deep_drawdown": "The stock fell more than 20% from its peak during this period.",
}
SIGNAL_ORDER = tuple(SIGNAL_TEXT)


def infer_signals(symbol, stats):
    """Which signals hold for this stock? (facts from the indicators -> logic rules)"""
    fact_values = (
        ("sma20", stats.get("sma20")), ("sma50", stats.get("sma50")),
        ("rsi", stats.get("rsi14")), ("pct_of_high", stats.get("pct_of_high")),
        ("volatility", stats.get("volatility")), ("drawdown", stats.get("max_drawdown")),
    )
    facts = tuple(((name, symbol, value), ()) for name, value in fact_values if value is not None)
    rules = facts + SIGNAL_RULES
    return [
        name for name in SIGNAL_ORDER
        if next(solve(((name, symbol),), {}, rules, count()), None) is not None
    ]
