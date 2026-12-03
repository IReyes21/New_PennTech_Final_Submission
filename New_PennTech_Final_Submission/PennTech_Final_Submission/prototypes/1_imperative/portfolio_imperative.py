"""PROTOTYPE 1 - IMPERATIVE PARADIGM

Problem (shared by all four prototypes): analyze a small investment portfolio -
what is it worth, what did it cost, which positions are losing money?

Imperative style = a program is a sequence of commands that change variables
step by step. Look for: explicit state (the running totals), sequence, loops,
conditions, and functions that carry out one step of the procedure.
"""

# Shared sample data: (symbol, shares, average cost per share, current price)
HOLDINGS = [
    ("AAPL", 10, 200.00, 255.42),
    ("MSFT", 5, 400.00, 420.00),
    ("AMD", 20, 90.00, 82.41),
    ("SOFI", 100, 12.00, 18.32),
]
CASH = 5000.00


def analyze(holdings, cash):
    """Walk through the holdings one at a time, updating the totals as we go."""
    total_value = 0.0          # explicit mutable state
    total_cost = 0.0
    losing = []
    best_symbol = None
    best_gain = None

    for symbol, shares, avg_cost, price in holdings:      # loop
        value = shares * price                             # sequence of steps
        cost = shares * avg_cost
        gain = value - cost
        total_value = total_value + value                  # state changes
        total_cost = total_cost + cost
        if gain < 0:                                       # condition
            losing.append(symbol)
        if best_gain is None or gain > best_gain:
            best_gain = gain
            best_symbol = symbol

    return {
        "total_value": round(total_value, 2),
        "total_cost": round(total_cost, 2),
        "total_gain": round(total_value - total_cost, 2),
        "net_worth": round(total_value + cash, 2),
        "losing": losing,
        "best": best_symbol,
    }


def simple_moving_average(prices, window):
    """Average of the last `window` prices, computed with a loop and a counter."""
    if window <= 0 or len(prices) < window:
        raise ValueError("need at least `window` prices")
    total = 0.0
    index = len(prices) - window
    while index < len(prices):                             # while loop
        total += prices[index]
        index += 1
    return round(total / window, 2)


def main():
    result = analyze(HOLDINGS, CASH)
    print("IMPERATIVE PROTOTYPE")
    for key in ("total_value", "total_cost", "total_gain", "net_worth"):
        print(f"{key:12} {result[key]:>10,.2f}")
    print("losing:", ", ".join(result["losing"]) or "none")
    print("best  :", result["best"])
    print("SMA(3) of 10,11,12,14:", simple_moving_average([10, 11, 12, 14], 3))


if __name__ == "__main__":
    main()
