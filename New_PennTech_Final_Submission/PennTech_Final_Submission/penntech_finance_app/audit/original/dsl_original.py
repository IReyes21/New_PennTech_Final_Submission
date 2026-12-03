"""PARADIGM: FUNCTIONAL  --  the PennTech finance DSL
Every step is a pure function. Data is immutable: evaluating a form returns
a NEW Context instead of changing the old one, and reduce (a fold) threads
the context through the list of expressions.

Expressions:
  (stock "AAPL")      select a stock
  (price)             price of the selected stock
  (position)          shares held of the selected stock and their value
  (return 30)         30-day return of the selected stock
  (profit 1000 15%)   amount grown by a percentage

Security: the text is only ever turned into data and matched against the
forms above. It is never passed to eval/exec or a shell.
"""
import re
from dataclasses import dataclass, replace
from functools import reduce


class DSLSyntaxError(ValueError):
    """The expression could not be read (bad quotes or unbalanced parentheses)."""


@dataclass(frozen=True)
class Symbol:
    """A bare word in the DSL, such as price or 15%."""
    name: str


@dataclass(frozen=True)
class Context:
    """Immutable state passed along while the expressions are evaluated."""
    symbol: object = None   # currently selected stock, or None
    market: tuple = ()      # rows of (symbol, price, return_30d)
    holdings: tuple = ()    # rows of (symbol, shares) from the account
    lines: tuple = ()       # output produced so far


_TOKEN = re.compile(r'\s*(?:(\()|(\))|"([^"]*)"|([^\s()"]+))')
_NUMBER = re.compile(r"^-?\d+(\.\d+)?$")


def tokenize(text):
    """Text -> tuple of (kind, value) tokens."""
    text = text.rstrip()
    tokens, position = [], 0
    while position < len(text):
        match = _TOKEN.match(text, position)
        if not match:
            raise DSLSyntaxError("Unterminated string in expression")
        opening, closing, string, word = match.groups()
        if opening:
            tokens.append(("open", "("))
        elif closing:
            tokens.append(("close", ")"))
        elif string is not None:
            tokens.append(("string", string))
        else:
            tokens.append(("word", word))
        position = match.end()
    return tuple(tokens)


def atom(word):
    """A number if it looks like one, otherwise a Symbol."""
    return float(word) if _NUMBER.match(word) else Symbol(word)


def read_form(tokens, index):
    """Read one form starting at tokens[index]; returns (form, next_index)."""
    kind, value = tokens[index]
    if kind == "close":
        raise DSLSyntaxError("Unexpected ) in expression")
    if kind == "string":
        return value, index + 1
    if kind == "word":
        return atom(value), index + 1
    items, index = (), index + 1
    while index < len(tokens) and tokens[index][0] != "close":
        item, index = read_form(tokens, index)
        items += (item,)
    if index >= len(tokens):
        raise DSLSyntaxError("Missing ) in expression")
    return items, index + 1


def parse(tokens):
    """Tokens -> tuple of forms (each form is a nested tuple)."""
    forms, index = (), 0
    while index < len(tokens):
        form, index = read_form(tokens, index)
        forms += (form,)
    return forms


def show(form):
    """Turn a parsed form back into text for error messages."""
    if isinstance(form, tuple):
        return "(" + " ".join(show(part) for part in form) + ")"
    if isinstance(form, Symbol):
        return form.name
    if isinstance(form, str):
        return f'"{form}"'
    return f"{form:g}"


def money(x):
    return f"${x:.2f}"


def signed_percent(x):
    return f"{x:+.2f}%"


def profit(amount, percent):
    return amount * (1 + percent / 100.0)


def parse_percent(x):
    """15 or 15% -> 15.0, or None if it is not a percentage."""
    if isinstance(x, float):
        return x
    if isinstance(x, Symbol) and x.name.endswith("%"):
        number = atom(x.name[:-1])
        return number if isinstance(number, float) else None
    return None


NO_STOCK_MESSAGE = 'Error: choose a known stock first, e.g. (stock "AAPL")'


def selected_row(ctx):
    return next((row for row in ctx.market if row[0] == ctx.symbol), None)


def emit(ctx, line):
    return replace(ctx, lines=ctx.lines + (line,))


def evaluate(ctx, form):
    """Evaluate one form: (Context, form) -> new Context."""
    if not (isinstance(form, tuple) and form and isinstance(form[0], Symbol)):
        return emit(ctx, f"Error: unknown expression {show(form)}")
    name, args = form[0].name, form[1:]

    if name == "stock" and len(args) == 1 and isinstance(args[0], str):
        return replace(ctx, symbol=args[0].upper())

    if name == "price" and not args:
        row = selected_row(ctx)
        if row is None:
            return emit(ctx, NO_STOCK_MESSAGE)
        return emit(ctx, f"{ctx.symbol} Price: {money(row[1])}")

    if name == "position" and not args:
        row = selected_row(ctx)
        if row is None:
            return emit(ctx, NO_STOCK_MESSAGE)
        shares = next((n for symbol, n in ctx.holdings if symbol == ctx.symbol), 0)
        return emit(ctx, f"{ctx.symbol} Position: {shares} shares = {money(shares * row[1])}")

    if name == "return" and len(args) == 1 and isinstance(args[0], float):
        row = selected_row(ctx)
        if row is None:
            return emit(ctx, NO_STOCK_MESSAGE)
        if args[0] != 30:
            return emit(ctx, "Error: only the 30-day return is available")
        return emit(ctx, f"30-Day Return: {signed_percent(row[2])}")

    if name == "profit" and len(args) == 2 and isinstance(args[0], float):
        percent = parse_percent(args[1])
        if percent is None:
            return emit(ctx, "Error: profit needs an amount and a percentage, e.g. (profit 1000 15%)")
        return emit(
            ctx,
            f"Profit on {money(args[0])} at {percent:.2f}%: {money(profit(args[0], percent))}",
        )

    return emit(ctx, f"Error: unknown expression {show(form)}")


def run_forms(forms, market, holdings=()):
    """Fold evaluate over the forms, starting from live market data and holdings."""
    final = reduce(evaluate, forms, Context(market=tuple(market), holdings=tuple(holdings)))
    return list(final.lines)


def stock_names(forms):
    """Which tickers does the program select? (needed to fetch their live data)"""
    return [
        form[1]
        for form in forms
        if isinstance(form, tuple) and len(form) == 2
        and form[0] == Symbol("stock") and isinstance(form[1], str)
    ]


def run_dsl(expression, market, holdings=()):
    """Text of a DSL program -> list of output lines."""
    return run_forms(parse(tokenize(expression)), market, holdings)
