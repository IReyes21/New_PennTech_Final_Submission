"""THE IDEA FINDER WORKFLOW  --  paradigms feeding each other
"""
from penntech.indicators import analyze_symbol
from penntech.java_engine import portfolio_metrics
from penntech.logic import pick_buys
from penntech.models import Portfolio, Stock
from penntech.racket_engine import run_dsl_engine
from penntech.screening import explain_screen, screen_with_sql


def stage(paradigm, title, lines, engine=None):
    return {"paradigm": paradigm, "title": title, "lines": list(lines), "engine": engine}


def research_workflow(rows, histories, current, budget, price_max, return_min, volume_min):
    """Screen -> analyze -> decide -> build portfolio -> project.

    rows       watchlist rows (symbol, price, return, volume)
    histories  {symbol: price history or None}
    current    the Portfolio the user holds today (not modified)
    """
    stages = []

    # 1. DECLARATIVE (SQL): which stocks pass the screening rule?
    shortlist = screen_with_sql(rows, price_max, return_min, volume_min)
    lines = [
        f"{r['symbol']}  ${r['price']:.2f}  {r['return']:+.2f}% (30d)  volume {r['volume']}M"
        for r in shortlist
    ]
    reasons = explain_screen(rows, price_max, return_min, volume_min)
    if not shortlist:
        lines.append(f"0 of {len(rows)} watchlist stocks passed. Try a higher price limit, a lower "
                     "return requirement, or add more stocks to your watchlist.")
    if reasons:
        lines += ["", "Left out:"] + [f"  {text}" for text in reasons]
    stages.append(stage("Declarative (SQL)", "Screen the watchlist", lines))

    # 2. IMPERATIVE: loop over the shortlist and measure the trend of each stock.
    analyses, uptrend, lines = {}, [], []
    for row in shortlist:
        symbol = row["symbol"]
        history = histories.get(symbol)
        if history is None:
            lines.append(f"{symbol}: no price history available, trend unknown")
            continue
        analysis = analyze_symbol(history)
        analyses[symbol] = analysis
        trending = analysis["average_5"] > analysis["average_20"]
        if trending:
            uptrend.append(symbol)
        lines.append(
            f"{symbol}: 5-day ${analysis['average_5']:.2f} vs 20-day ${analysis['average_20']:.2f}"
            f" -> {'uptrend' if trending else 'no uptrend'}"
        )
    stages.append(stage("Imperative", "Measure each shortlisted trend", lines or ["Nothing to analyze: no stock passed the screen."]))

    # 3. DECLARATIVE (logic): rules combine facts from stages 1-2 and the portfolio.
    held = [stock.symbol for stock in current.stocks]
    shortlisted = [row["symbol"] for row in shortlist]
    buys = pick_buys(shortlisted, uptrend, held)
    skipped = [s for s in shortlisted if s not in buys]
    stages.append(stage("Declarative (logic)", "buy(S) :- shortlisted(S), uptrend(S), not held(S)", [
        "Buy: " + (", ".join(buys) if buys else "nothing"),
        *(f"Skip {s}: " + ("already held" if s in held else "no uptrend") for s in skipped),
    ]))

    # 4. OBJECT-ORIENTED: build a what-if Portfolio from the buys (Java does the math).
    what_if = Portfolio(current.owner)
    what_if.cash = current.cash
    for stock in current.stocks:
        what_if.add_stock(stock)
    plan, lines = [], []
    if buys:
        per_stock = budget / len(buys)
        for symbol in buys:
            row = next(r for r in shortlist if r["symbol"] == symbol)
            shares = int(per_stock // row["price"])
            if shares < 1:
                lines.append(f"{symbol}: ${per_stock:,.2f} is not enough for one share at ${row['price']:.2f}")
                continue
            what_if.add_stock(Stock(symbol, shares, row["price"], analyses[symbol]["daily_change"]))
            plan.append({"symbol": symbol, "shares": shares, "price": row["price"],
                         "cost": round(shares * row["price"], 2), "return": row["return"]})
            lines.append(f"Buy {shares} {symbol} at ${row['price']:.2f} = ${shares * row['price']:,.2f}")
    before, java_engine = portfolio_metrics(current)
    after, _ = portfolio_metrics(what_if)
    value_before, value_after = before["holdings_value"], after["holdings_value"]
    lines.append(f"Holdings value: ${value_before:,.2f} -> ${value_after:,.2f}")
    stages.append(stage("Object-oriented", f"What-if portfolio with ${budget:,.2f} to invest",
                        lines, java_engine))

    # 5. FUNCTIONAL: a DSL program is written from stage 4 and evaluated by Racket.
    holdings = [(stock.symbol, stock.shares) for stock in what_if.stocks]
    market = [(row["symbol"], row["price"], row["return"]) for row in shortlist]
    program = []
    for item in plan:
        cost, change = f"{item['cost']:.2f}", f"{item['return']:.2f}%"
        program.append(f'(stock "{item["symbol"]}") (price) (position) (return 30) (profit {cost} {change})')
    output, dsl_engine = run_dsl_engine("\n".join(program), market, holdings) if program else ([], None)
    stages.append(stage("Functional (DSL)", "Project each new position (if its last 30 days repeat)",
                        [*program, "", *output] if program else ["No new positions to project."],
                        dsl_engine))

    return {"stages": stages, "buys": buys, "plan": plan,
            "value_before": round(value_before, 2), "value_after": round(value_after, 2)}
