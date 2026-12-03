"""Declarative paradigm (SQL): the stock screener. You state WHAT you want in
sql/screener.sql; SQLite decides how to find it. sql/screener_explain.sql says
why a stock was left out.
"""
import sqlite3

from penntech import config


SCREENER_SQL = config.read_sql("screener.sql")


def _screener_query(sql_text, rows, limits):
    """Load the watchlist rows into a throwaway table and run a .sql file on it."""
    connection = sqlite3.connect(":memory:")
    try:
        connection.execute(config.read_sql("screener_table.sql"))
        connection.executemany(
            "INSERT INTO stocks VALUES (?, ?, ?, ?)",
            [(r["symbol"], r["price"], r["return"], r["volume"]) for r in rows],
        )
        return connection.execute(sql_text, limits).fetchall()
    finally:
        connection.close()


def screen_with_sql(rows, price_max, return_min, volume_min):
    found = _screener_query(SCREENER_SQL, rows, (price_max, return_min, volume_min))
    return [{"symbol": s, "price": p, "return": r, "volume": v} for s, p, r, v in found]


def explain_screen(rows, price_max, return_min, volume_min):
    """Plain-English reasons each non-matching stock was left out (decided in SQL)."""
    found = _screener_query(config.read_sql("screener_explain.sql"), rows, (price_max, return_min, volume_min))
    reasons = []
    for symbol, price, ret, volume, price_ok, return_ok, volume_ok in found:
        why = []
        if not price_ok:
            why.append(f"price ${price:,.2f} is not under ${price_max:,.2f}")
        if not return_ok:
            why.append(f"30-day return {ret:+.2f}% is not over {return_min:g}%")
        if not volume_ok:
            why.append(f"volume {volume:g}M is not over {volume_min:g}M")
        if why:
            reasons.append(f"{symbol}: " + "; ".join(why))
    return reasons
