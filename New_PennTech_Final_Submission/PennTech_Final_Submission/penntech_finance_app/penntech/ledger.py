"""PARADIGM: DECLARATIVE (SQL)  --  the persistent ledger and watchlist
The SQL itself lives in sql/*.sql. Your account is never stored as a balance:
every order is one row in the `trades` table, and cash, positions and profit
are derived from that history.
"""
import math
import sqlite3
import threading
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from functools import reduce

from penntech import config, market
from penntech.java_engine import portfolio_metrics
from penntech.market import normalize_symbol, summarize
from penntech.models import Portfolio, Stock


SCHEMA = config.read_sql("schema.sql")
DEFAULT_WATCHLIST = ["AAPL", "MSFT", "NVDA", "AMD", "SOFI", "PLTR"]

_ready = set()
_ready_lock = threading.Lock()


def utc_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def connect():
    """Open the database, creating the tables on first use."""
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    with _ready_lock:
        if config.DB_PATH not in _ready:
            first_run = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'watchlist'"
            ).fetchone() is None
            conn.executescript(SCHEMA)
            if first_run:
                conn.executemany(
                    "INSERT INTO watchlist (symbol, added) VALUES (?, ?)",
                    [(symbol, utc_now()) for symbol in DEFAULT_WATCHLIST],
                )
            conn.commit()
            _ready.add(config.DB_PATH)
    return conn


class OrderError(ValueError):
    """An order was rejected (bad input, not enough cash, not enough shares)."""


@dataclass(frozen=True)
class Book:
    """Immutable snapshot of the account after some trades (functional paradigm)."""
    positions: tuple = ()     # ((symbol, shares, total_cost), ...) in the order first bought
    cash: float = 0.0
    realized: float = 0.0


def _change_position(positions, symbol, shares, cost):
    """Return a NEW positions tuple with `symbol` set to (shares, cost); shares == 0 removes it."""
    if not any(s == symbol for s, _, _ in positions):
        return positions + (((symbol, shares, cost),) if shares else ())
    return tuple(
        entry for entry in
        ((symbol, shares, cost) if s == symbol else (s, n, c) for s, n, c in positions)
        if entry[1]
    )


def apply_trade(book, trade):
    """Pure function: (Book, trade) -> a NEW Book. Nothing is modified."""
    symbol, shares, price = trade["symbol"], trade["shares"], trade["price"]
    owned, cost = next(((n, c) for s, n, c in book.positions if s == symbol), (0, 0.0))
    if trade["side"] == "BUY":
        return replace(
            book,
            positions=_change_position(book.positions, symbol, owned + shares, cost + shares * price),
            cash=book.cash - shares * price,
        )
    if owned < shares:
        raise ValueError(f"Inconsistent trade history for {symbol}")
    average = cost / owned
    return replace(
        book,
        positions=_change_position(book.positions, symbol, owned - shares, cost - average * shares),
        cash=book.cash + shares * price,
        realized=book.realized + (price - average) * shares,
    )


def positions_from_trades(trades, starting_cash=None):
    """Replay the ledger with a fold (reduce) -> (positions, cash, realized_profit).

    positions maps symbol -> (shares, average_cost). Selling uses average cost.
    The starting cash is read from config only here, at the edge of the function.
    """
    start = Book(cash=config.STARTING_CASH if starting_cash is None else starting_cash)
    book = reduce(apply_trade, trades, start)
    return {s: (n, c / n) for s, n, c in book.positions}, book.cash, book.realized


def load_trades(conn):
    rows = conn.execute("SELECT id, ts, symbol, side, shares, price FROM trades ORDER BY id")
    return [dict(row) for row in rows]


def parse_shares(raw):
    try:
        value = float(raw)
    except (TypeError, ValueError):
        raise OrderError("Shares must be a whole number.") from None
    if not math.isfinite(value) or value != int(value) or not 1 <= value <= 1_000_000:
        raise OrderError("Shares must be a whole number between 1 and 1,000,000.")
    return int(value)


def place_order(conn, symbol, side, shares, price):
    """Validate an order against the ledger and record it. Returns the trade."""
    symbol = normalize_symbol(symbol)
    side = str(side).upper()
    if side not in ("BUY", "SELL"):
        raise OrderError("Side must be BUY or SELL.")
    shares = parse_shares(shares)
    if not (isinstance(price, (int, float)) and math.isfinite(price) and price > 0):
        raise OrderError("A valid price is required.")

    conn.execute("BEGIN IMMEDIATE")  # lock so two orders cannot spend the same cash
    try:
        positions, cash, _ = positions_from_trades(load_trades(conn))
        cost = shares * price
        if side == "BUY" and cost > cash + 1e-9:
            raise OrderError(f"Not enough cash: this order costs ${cost:,.2f} and you have ${cash:,.2f}.")
        owned = positions.get(symbol, (0, 0.0))[0]
        if side == "SELL" and owned < shares:
            raise OrderError(f"You only hold {owned} shares of {symbol}.")
        stamp = utc_now()
        cursor = conn.execute(
            "INSERT INTO trades (ts, symbol, side, shares, price) VALUES (?, ?, ?, ?, ?)",
            (stamp, symbol, side, shares, price),
        )
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    return {"id": cursor.lastrowid, "ts": stamp, "symbol": symbol, "side": side,
            "shares": shares, "price": round(price, 4), "total": round(cost, 2)}


def get_watchlist(conn):
    return [row["symbol"] for row in conn.execute("SELECT symbol FROM watchlist ORDER BY rowid")]


def build_portfolio(conn):
    """Ledger + live quotes -> a Portfolio object. Returns (portfolio, realized, trades)."""
    trades = load_trades(conn)
    positions, cash, realized = positions_from_trades(trades)
    portfolio = Portfolio(config.OWNER)
    portfolio.cash = cash
    histories = market.get_histories(list(positions))
    for symbol, (shares, average_cost) in positions.items():
        history = histories.get(symbol)
        if history is None:  # no quote available: value the position at cost
            stock = Stock(symbol, shares, average_cost, 0.0, average_cost)
            stock.live = False
        else:
            quote = summarize(history)
            stock = Stock(symbol, shares, quote["price"], quote["daily_change"], average_cost)
        portfolio.add_stock(stock)
    return portfolio, realized, trades


def ledger_activity(conn):
    """Per-symbol activity computed by the database view (sql/ledger_summary.sql)."""
    return [dict(row) for row in conn.execute(config.read_sql("ledger_summary.sql"))]


def portfolio_payload(portfolio, realized, trades):
    metrics, engine = portfolio_metrics(portfolio)
    net = metrics["net_worth"]
    positions = []
    for stock in sorted(portfolio.stocks, key=lambda s: metrics["positions"][s.symbol]["value"], reverse=True):
        m = metrics["positions"][stock.symbol]
        positions.append({
            "symbol": stock.symbol, "shares": stock.shares,
            "price": round(stock.price, 2), "avg_cost": round(stock.avg_cost, 2),
            "value": round(m["value"], 2), "cost": round(m["cost"], 2),
            "unrealized": round(m["unrealized"], 2),
            "unrealized_pct": round(m["unrealized"] / m["cost"] * 100, 2) if m["cost"] else 0.0,
            "daily_gain": round(m["daily_gain"], 2),
            "weight": round(m["weight"], 2),
            "live": stock.live,
        })
    return {
        "owner": portfolio.owner,
        "engine": engine,
        "cash": round(metrics["cash"], 2),
        "cash_weight": round(metrics["cash"] / net * 100, 2) if net else 0.0,
        "holdings_value": round(metrics["holdings_value"], 2),
        "net_worth": round(net, 2),
        "starting_cash": config.STARTING_CASH,
        "daily_gain": round(metrics["daily_gain"], 2),
        "unrealized": round(metrics["unrealized"], 2),
        "realized": round(realized, 2),
        "positions": positions,
        "trades": list(reversed(trades))[:50],
        "trade_count": len(trades),
    }
