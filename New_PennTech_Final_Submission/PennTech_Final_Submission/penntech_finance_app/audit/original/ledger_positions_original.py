"""ORIGINAL AI-generated code, preserved exactly as generated (before the paradigm audit).
Only change: STARTING_CASH is a module constant here instead of config.STARTING_CASH so the
file can run on its own for comparison tests."""
STARTING_CASH = 100_000.0


def positions_from_trades(trades):
    """Replay the ledger (pure function) -> (positions, cash, realized_profit).

    positions maps symbol -> (shares, average_cost). Selling uses average cost.
    """
    held = {}
    cash, realized = STARTING_CASH, 0.0
    for trade in trades:
        symbol, shares, price = trade["symbol"], trade["shares"], trade["price"]
        owned, cost = held.get(symbol, (0, 0.0))
        if trade["side"] == "BUY":
            owned, cost = owned + shares, cost + shares * price
            cash -= shares * price
        else:
            if owned < shares:
                raise ValueError(f"Inconsistent trade history for {symbol}")
            average = cost / owned
            realized += (price - average) * shares
            owned, cost = owned - shares, cost - average * shares
            cash += shares * price
        if owned:
            held[symbol] = (owned, cost)
        else:
            held.pop(symbol, None)
    return {s: (n, c / n) for s, (n, c) in held.items()}, cash, realized
