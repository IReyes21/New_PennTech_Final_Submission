"""PROTOTYPE 3 - FUNCTIONAL PARADIGM

Functional style = compute by applying pure functions to immutable data.
Look for: frozen (unchangeable) data, functions with no side effects,
map / filter / reduce, functions passed as arguments, recursion, no loops
that update variables.

The same idea, written in Racket, is in racket/DSL_1.rkt and racket/DSL_2.rkt.
"""
from dataclasses import dataclass
from functools import reduce


@dataclass(frozen=True)          # frozen = the data can never be modified
class Holding:
    symbol: str
    shares: int
    avg_cost: float
    price: float


HOLDINGS = (
    Holding("AAPL", 10, 200.00, 255.42),
    Holding("MSFT", 5, 400.00, 420.00),
    Holding("AMD", 20, 90.00, 82.41),
    Holding("SOFI", 100, 12.00, 18.32),
)
CASH = 5000.00


# Small pure functions: the output depends only on the input.
def value(h): return h.shares * h.price
def cost(h): return h.shares * h.avg_cost
def gain(h): return value(h) - cost(h)


def total(measure, holdings):
    """Higher-order: `measure` is a function passed in. reduce folds the list to one number."""
    return round(reduce(lambda acc, h: acc + measure(h), holdings, 0.0), 2)


def where(predicate):
    """Returns a NEW function (a closure) that filters holdings with `predicate`."""
    return lambda holdings: tuple(filter(predicate, holdings))


losers = where(lambda h: gain(h) < 0)
winners = where(lambda h: gain(h) > 0)


def symbols(holdings):
    return tuple(map(lambda h: h.symbol, holdings))


def ranked_by_gain(holdings):
    return tuple(sorted(holdings, key=gain, reverse=True))     # returns a new tuple


def with_price(holdings, symbol, new_price):
    """'Update' a price without mutation: build a new tuple with a changed copy."""
    return tuple(
        Holding(h.symbol, h.shares, h.avg_cost, new_price) if h.symbol == symbol else h
        for h in holdings
    )


def compound(amount, rate_percent, years):
    """Recursion instead of a loop: amount grown by rate for `years` years."""
    if years == 0:
        return round(amount, 2)
    return compound(amount * (1 + rate_percent / 100), rate_percent, years - 1)


def main():
    print("FUNCTIONAL PROTOTYPE")
    print("net worth :", round(total(value, HOLDINGS) + CASH, 2))
    print("total gain:", total(gain, HOLDINGS))
    print("losers    :", symbols(losers(HOLDINGS)))
    print("ranked    :", symbols(ranked_by_gain(HOLDINGS)))
    print("1000 at 7% for 3 years:", compound(1000, 7, 3))


if __name__ == "__main__":
    main()
