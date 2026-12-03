"""AI ANALYST  --  ask any question about your portfolio or any stock.

How an answer is made:
  1. Find the stock tickers in the question (AAPL, "apple", "$nvda", or anything you own
     or watch).
  2. Gather the facts: your paper portfolio from the SQL ledger, your watchlist, and live
     price statistics and signals for the stocks involved.
  3. Answer. Without an API key a built-in rule engine answers from those facts, so the
     analyst always works offline. If ANTHROPIC_API_KEY is set, Claude answers using the
     same facts (and nothing else), and the rule engine is the fallback if the AI service
     is down.

AI output is shown as text only and is never executed. Answers are educational, not
investment advice.
"""
import json
import re
from contextlib import closing

from penntech import analyst, config, ledger, market
from penntech.agents import find_symbols
from penntech.indicators import chart_payload
from penntech.logic import SIGNAL_TEXT, infer_signals
from penntech.market import RANGES, SYMBOL_PATTERN, summarize

MAX_QUESTION_CHARS = 500
MAX_HISTORY_TURNS = 6
MAX_HISTORY_CHARS = 1500
MAX_STOCKS = 8

DISCLAIMER = "This is an educational reading of price data, not investment advice."

SYSTEM_PROMPT = (
    "You are the AI analyst inside PennTech Finance, a paper-trading and research app. "
    "Answer the user's question using ONLY the JSON data supplied in their latest message "
    "(their paper portfolio, watchlist and market figures). If the data needed is not "
    "there, say so plainly instead of guessing. Do not predict prices and do not tell the "
    "user to buy or sell; you may explain what the figures and indicators show, the risks, "
    "and the trade-offs. Be concrete, use the user's actual numbers, keep answers under "
    "150 words unless asked for more, and write plain text with no tables or markdown."
)


# --------------------------------------------------------------------- facts

def money(value):
    return f"-${abs(value):,.2f}" if value < 0 else f"${value:,.2f}"


def pct(value):
    return f"{value:+.2f}%"


def clean_history(raw):
    """Validate chat history from the browser: [{"role", "content"}, ...] -> safe list."""
    turns = []
    if not isinstance(raw, list):
        return turns
    for item in raw[-MAX_HISTORY_TURNS:]:
        if not isinstance(item, dict):
            continue
        role, text = item.get("role"), item.get("content")
        if role in ("user", "assistant") and isinstance(text, str) and text.strip():
            turns.append({"role": role, "content": text.strip()[:MAX_HISTORY_CHARS]})
    while turns and turns[0]["role"] != "user":   # a conversation must start with the user
        turns.pop(0)
    return turns


def portfolio_snapshot():
    """(portfolio payload, watchlist symbols), read from the ledger plus live quotes."""
    with closing(ledger.connect()) as conn:
        portfolio, realized, trades = ledger.build_portfolio(conn)
        watchlist = ledger.get_watchlist(conn)
    return ledger.portfolio_payload(portfolio, realized, trades), watchlist


def stock_facts(symbols):
    """Live statistics and signals per symbol (symbols without price data are omitted)."""
    facts = {}
    histories = market.get_histories(symbols, RANGES["6M"][0])
    for symbol in symbols:
        history = histories.get(symbol)
        if history is None:
            continue
        stats = chart_payload(symbol, "6M", history)["stats"]
        facts[symbol] = {"stats": stats, "signals": infer_signals(symbol, stats),
                         "as_of": history["dates"][-1], "stale": history["stale"]}
    return facts


def watchlist_rows(symbols):
    rows = []
    for symbol, history in market.get_histories(symbols).items():
        if history is not None:
            quote = summarize(history)
            rows.append({"symbol": symbol, "price": round(quote["price"], 2),
                         "daily_change": round(quote["daily_change"], 2),
                         "return_30d": round(quote["return_30d"], 2)})
    return rows


NOT_STOCKS = {"RSI", "SMA", "AI", "ETF", "PE", "EPS", "IPO", "CEO", "ROI", "YTD", "SQL", "DSL", "ATH", "AM", "PM"}


def find_question_symbols(question, known, history):
    """Tickers in the question. `known` are symbols the user owns or watches, which are
    recognised even when typed in lower case."""
    found = [s for s in find_symbols(question) if s not in NOT_STOCKS or s in known]
    for match in re.findall(r"\$([A-Za-z][A-Za-z.\-]{0,9})\b", question):
        symbol = match.upper()
        if SYMBOL_PATTERN.match(symbol) and symbol not in found:
            found.append(symbol)
    for word in re.findall(r"[A-Za-z][A-Za-z.\-]{0,9}", question):
        symbol = word.upper()
        if symbol in known and symbol not in found:
            found.append(symbol)
    if not found and re.search(r"\b(it|its|that|this|them|those|they)\b", question.lower()):
        for turn in reversed(history):          # follow-up: reuse the last stock discussed
            if turn["role"] == "user":
                earlier = find_symbols(turn["content"])
                if earlier:
                    return earlier[:1]
    return found[:5]


def build_context(question, history):
    """Everything the analyst knows for this question."""
    portfolio, watchlist = portfolio_snapshot()
    held = [p["symbol"] for p in portfolio["positions"]]
    mentioned = find_question_symbols(question, set(held) | set(watchlist), history)
    wanted = list(dict.fromkeys(mentioned + held))[:MAX_STOCKS]
    return {"portfolio": portfolio, "watchlist": watchlist, "mentioned": mentioned,
            "facts": stock_facts(wanted), "watch_rows": None}


# --------------------------------------------------------------- rule engine

GLOSSARY = (
    (r"\brsi\b|relative strength", "RSI (relative strength index) scores recent price momentum from 0 to 100. "
     "Above 70 is often read as overbought (it may have run up too fast); below 30 as oversold. "
     "It is a hint about momentum, not a prediction."),
    (r"moving average|\bsma\b", "A moving average is the average closing price over the last N days. "
     "This app uses 20 and 50 days. When the 20-day line is above the 50-day line the trend is "
     "pointing up; below it, down."),
    (r"volatil", "Volatility measures how much a stock's price swings, shown as an annual percentage. "
     "Higher means bigger ups and downs, so a position can gain or lose more in a short time."),
    (r"drawdown", "Maximum drawdown is the biggest peak-to-trough fall in the period. It shows the worst "
     "loss a holder would have sat through."),
    (r"diversif", "Diversification means spreading money across several holdings so one bad stock "
     "cannot sink the whole portfolio. Fewer, larger positions mean more concentration risk."),
    (r"unrealized|realized", "Unrealized gain or loss is on stock you still hold (price now versus your average "
     "cost). Realized gain or loss is locked in when you sell."),
    (r"paper trad", "Paper trading means practising with simulated money. Orders fill at the latest "
     "available price and no real money is involved."),
)
_EXPLAIN = re.compile(r"\b(what is|what's|what are|explain|meaning of|mean|define)\b")


def _word(*words):
    return re.compile(r"\b(" + "|".join(words) + r")\b")


INTENTS = (
    ("cash", _word("cash", "buying power", "afford", "dry powder")),
    ("bestworst", _word("best", "worst", "winner", "winners", "loser", "losers", "top", "biggest",
                        "most profitable", "losing", "gaining", "performing", "performer", "performers")),
    ("allocation", _word("diversif\\w*", "concentrat\\w*", "allocation", "weight", "weights", "risk",
                         "risky", "balanced", "exposure", "overweight")),
    ("trades", _word("trade", "trades", "history", "bought", "sold", "orders", "recent", "activity")),
    ("ideas", _word("idea", "ideas", "opportunity", "opportunities", "screen", "recommend", "recommendation",
                    "suggest", "suggestion", "candidates")),
    ("watchlist", _word("watchlist", "watching", "watch")),
    ("holdings", _word("holdings", "positions", "own", "owned", "shares", "stocks i have", "my stocks")),
    ("overview", _word("portfolio", "net worth", "account", "balance sheet", "worth", "doing", "performance",
                       "profit", "loss", "gain", "return", "summary", "overview")),
)
_PORTFOLIO_REF = re.compile(r"\b(my|mine|i|i've|i'm|am i)\b")


def overview_text(p):
    start = p["starting_cash"]
    total_return = (p["net_worth"] - start) / start * 100 if start else 0.0
    direction = "up" if p["net_worth"] >= start else "down"
    if not p["positions"]:
        return (f"You do not hold any stocks yet. Your paper account has {money(p['cash'])} in cash "
                f"(you started with {money(start)}). Open Portfolio & trading to place an order, or load "
                "the demo portfolio there to see the analyst work on real holdings.")
    lines = [
        f"Your paper portfolio is worth {money(p['net_worth'])}: {money(p['holdings_value'])} across "
        f"{len(p['positions'])} position{'s' if len(p['positions']) != 1 else ''} and {money(p['cash'])} in cash "
        f"({p['cash_weight']:.1f}% of the account).",
        f"Against your {money(start)} starting balance you are {direction} "
        f"{money(abs(p['net_worth'] - start))} ({pct(total_return)}).",
        f"Today your holdings moved {money(p['daily_gain'])}. Unrealized gain/loss is {money(p['unrealized'])} "
        f"and realized is {money(p['realized'])}.",
    ]
    return "\n".join(lines)


def holdings_text(p):
    if not p["positions"]:
        return "You do not hold any stocks right now."
    lines = ["Your holdings (largest first):"]
    for s in p["positions"]:
        lines.append(f"- {s['symbol']}: {s['shares']:g} shares at {money(s['price'])} (avg cost {money(s['avg_cost'])}), "
                     f"worth {money(s['value'])}, {pct(s['unrealized_pct'])} unrealized, {s['weight']:.1f}% of the account.")
    return "\n".join(lines)


def cash_text(p):
    text = f"You have {money(p['cash'])} in cash, {p['cash_weight']:.1f}% of your {money(p['net_worth'])} account."
    if p["positions"] and p["cash_weight"] > 50:
        text += " More than half the account is idle cash, which is low risk but earns nothing from market moves."
    return text


def bestworst_text(p):
    if not p["positions"]:
        return "There are no holdings to rank yet."
    ranked = sorted(p["positions"], key=lambda s: s["unrealized_pct"], reverse=True)
    best, worst = ranked[0], ranked[-1]
    lines = [f"Best performer since you bought: {best['symbol']} at {pct(best['unrealized_pct'])} ({money(best['unrealized'])})."]
    if len(ranked) > 1:
        lines.append(f"Weakest: {worst['symbol']} at {pct(worst['unrealized_pct'])} ({money(worst['unrealized'])}).")
    mover = max(p["positions"], key=lambda s: abs(s["daily_gain"]))
    if mover["daily_gain"]:
        lines.append(f"Biggest move today: {mover['symbol']} ({money(mover['daily_gain'])}).")
    return "\n".join(lines)


def allocation_text(p, facts):
    positions = p["positions"]
    if not positions:
        return "With no holdings there is nothing to diversify yet. The account is 100% cash."
    lines = []
    top = positions[0]
    lines.append(f"Your largest position is {top['symbol']} at {top['weight']:.1f}% of the account.")
    top3 = sum(s["weight"] for s in positions[:3])
    lines.append(f"The top three holdings make up {top3:.1f}%, cash is {p['cash_weight']:.1f}%, and you hold "
                 f"{len(positions)} stock{'s' if len(positions) != 1 else ''}.")
    notes = []
    if top["weight"] > 30:
        notes.append(f"{top['symbol']} is over 30% of the account, so that one stock drives your results.")
    if len(positions) < 4:
        notes.append("Holding fewer than four stocks means high concentration risk.")
    risky = [s["symbol"] for s in positions
             if facts.get(s["symbol"]) and "high_volatility" in facts[s["symbol"]]["signals"]]
    if risky:
        notes.append(f"High-volatility holdings: {', '.join(risky)}.")
    if not notes:
        notes.append("Nothing stands out as unusually concentrated.")
    return "\n".join(lines + notes)


def trades_text(p):
    if not p["trades"]:
        return "You have not placed any trades yet."
    lines = [f"Your {min(5, len(p['trades']))} most recent trades (of {p['trade_count']}):"]
    for t in p["trades"][:5]:
        lines.append(f"- {t['ts'][:10]}: {t['side']} {t['shares']:g} {t['symbol']} at {money(t['price'])}.")
    return "\n".join(lines)


def watchlist_text(rows, symbols):
    if not symbols:
        return "Your watchlist is empty. Open any stock in Stock research and add it to the watchlist."
    if not rows:
        return "Live prices for your watchlist are unavailable right now."
    ranked = sorted(rows, key=lambda r: r["return_30d"], reverse=True)
    lines = ["Your watchlist by 30-day return:"]
    for r in ranked:
        lines.append(f"- {r['symbol']}: {money(r['price'])}, {pct(r['return_30d'])} over 30 days, {pct(r['daily_change'])} today.")
    return "\n".join(lines)


def ideas_text(rows, held):
    candidates = [r for r in rows if r["symbol"] not in held]
    if not candidates:
        return ("There are no unowned stocks on your watchlist to review. Add some from Stock research, "
                "then use the Idea finder to screen them.")
    best = max(candidates, key=lambda r: r["return_30d"])
    return (f"Of the stocks you watch but do not own, {best['symbol']} has the strongest 30-day return "
            f"({pct(best['return_30d'])}, now {money(best['price'])}). Strong recent momentum is not a reason "
            "to buy by itself. The Idea finder tab screens the whole watchlist with your limits and builds a "
            "what-if portfolio.")


def stock_text(symbol, fact, p):
    s = fact["stats"]
    lines = [
        f"{symbol} is at {money(s['price'])}, {pct(s['change_pct'])} today and {pct(s['period_return'])} over 6 months "
        f"(range {money(s['low'])} to {money(s['high'])}, now {s['pct_of_high']:.0f}% of the high).",
        f"RSI is {s['rsi14']:.0f}; annual volatility {s['volatility']:.0f}%; worst drop in the period {s['max_drawdown']:.1f}%.",
    ]
    lines += [SIGNAL_TEXT[name] for name in fact["signals"]] or ["No strong technical signal is active right now."]
    held = next((x for x in p["positions"] if x["symbol"] == symbol), None)
    if held:
        lines.append(f"You own {held['shares']:g} shares (avg cost {money(held['avg_cost'])}), worth {money(held['value'])}, "
                     f"{pct(held['unrealized_pct'])} unrealized, {held['weight']:.1f}% of the account.")
    if fact["stale"]:
        lines.append("Note: prices could not be refreshed, so this uses the last saved data.")
    return "\n".join(lines)


def compare_text(symbols, facts):
    rows = [(s, facts[s]["stats"]) for s in symbols if s in facts]
    lines = []
    for symbol, s in rows:
        lines.append(f"- {symbol}: {money(s['price'])}, 6-month return {pct(s['period_return'])}, RSI {s['rsi14']:.0f}, "
                     f"volatility {s['volatility']:.0f}%, worst drop {s['max_drawdown']:.1f}%.")
    if len(rows) >= 2:
        momentum = max(rows, key=lambda r: r[1]["period_return"])[0]
        steady = min(rows, key=lambda r: r[1]["volatility"])[0]
        lines.append(f"{momentum} has the stronger 6-month momentum and {steady} has been the steadier ride. "
                     "Which is better depends on how much risk you are comfortable with.")
    return "\n".join(lines)


_WHATIF = re.compile(r"\b(buy|buying|purchase|add)\b.*?(\d+(?:\.\d+)?)\s*(?:shares?|stocks?)|"
                     r"(\d+(?:\.\d+)?)\s*(?:shares?|stocks?)\b.*?\b(buy|buying|purchase)\b")


def whatif_text(symbol, fact, p, shares):
    price = fact["stats"]["price"]
    cost = price * shares
    after_cash = p["cash"] - cost
    if after_cash < 0:
        return (f"Buying {shares:g} shares of {symbol} at {money(price)} would cost {money(cost)}, but you have only "
                f"{money(p['cash'])} in cash.")
    held = next((x for x in p["positions"] if x["symbol"] == symbol), None)
    new_value = (held["value"] if held else 0) + cost
    weight = new_value / p["net_worth"] * 100 if p["net_worth"] else 0.0
    return (f"Buying {shares:g} shares of {symbol} at {money(price)} would cost {money(cost)}, leaving {money(after_cash)} "
            f"in cash. {symbol} would then be about {weight:.1f}% of your account. This only simulates the order; "
            "use Portfolio & trading to place it.")


def glossary_answer(question):
    text = question.lower()
    if not _EXPLAIN.search(text):
        return None
    hits = [answer for pattern, answer in GLOSSARY if re.search(pattern, text)]
    return "\n\n".join(hits[:2]) if hits else None


HELP = ("I can answer questions about your paper portfolio and about any stock. Try:\n"
        "- How is my portfolio doing?\n- Which of my stocks is doing best?\n- Am I too concentrated in one stock?\n"
        "- What do you think of NVDA?  /  Compare AAPL and MSFT\n- What happens if I buy 10 shares of TSLA?\n"
        "- What is RSI?")


def rule_based_answer(question, ctx):
    """Answer from the gathered facts alone. Returns the answer text."""
    text = question.lower()
    p, facts, mentioned = ctx["portfolio"], ctx["facts"], ctx["mentioned"]
    held = {x["symbol"] for x in p["positions"]}

    explanation = glossary_answer(question)
    if explanation:
        return explanation

    sections = []
    resolved = [s for s in mentioned if s in facts]
    missing = [s for s in mentioned if s not in facts]

    whatif = _WHATIF.search(text)
    if whatif and resolved:
        shares = float(whatif.group(2) or whatif.group(3))
        if 0 < shares <= 1_000_000:
            return whatif_text(resolved[0], facts[resolved[0]], p, shares)

    if len(resolved) >= 2 and re.search(r"\b(compare|versus|vs|better|which|or|against)\b", text):
        sections.append(compare_text(resolved, facts))
        return "\n".join(sections + [DISCLAIMER])

    matched = [name for name, pattern in INTENTS if pattern.search(text)]
    if resolved and matched:   # "my AAPL" / "AAPL return" are about the stock, not the whole account
        matched = [m for m in matched if m in ("cash", "trades", "watchlist", "ideas", "bestworst", "allocation")]
    if not resolved and not matched and _PORTFOLIO_REF.search(text) and re.search(r"\b(stocks?|portfolio|money|investments?)\b", text):
        matched = ["overview"]
    if "watchlist" in matched or "ideas" in matched:
        ctx["watch_rows"] = watchlist_rows(ctx["watchlist"])

    for name in matched[:3]:
        if name == "overview":
            sections.append(overview_text(p))
        elif name == "holdings":
            sections.append(holdings_text(p))
        elif name == "cash":
            sections.append(cash_text(p))
        elif name == "bestworst":
            sections.append(bestworst_text(p))
        elif name == "allocation":
            sections.append(allocation_text(p, facts))
        elif name == "trades":
            sections.append(trades_text(p))
        elif name == "watchlist":
            sections.append(watchlist_text(ctx["watch_rows"], ctx["watchlist"]))
        elif name == "ideas":
            sections.append(ideas_text(ctx["watch_rows"], held))

    for symbol in resolved[:3]:
        sections.append(stock_text(symbol, facts[symbol], p))
    if missing and not sections:
        sections.append(f"I could not find price data for {', '.join(missing)}. Check the ticker and try again.")
    if not sections:
        return HELP
    if resolved or any(m in ("allocation", "ideas", "bestworst") for m in matched):
        sections.append(DISCLAIMER)
    return "\n\n".join(sections)


# --------------------------------------------------------------------- Claude

def compact_context(ctx):
    """The facts sent to Claude: numbers only, no free text from the user."""
    p = ctx["portfolio"]
    portfolio = {key: p[key] for key in ("cash", "cash_weight", "holdings_value", "net_worth", "starting_cash",
                                         "daily_gain", "unrealized", "realized", "trade_count")}
    portfolio["positions"] = p["positions"]
    portfolio["recent_trades"] = [{k: t[k] for k in ("ts", "symbol", "side", "shares", "price")} for t in p["trades"][:10]]
    stocks = {}
    for symbol, fact in ctx["facts"].items():
        stocks[symbol] = {**fact["stats"], "signals": fact["signals"], "as_of": fact["as_of"]}
    return {"portfolio": portfolio, "watchlist": ctx["watchlist"], "stocks": stocks,
            "watchlist_prices": ctx["watch_rows"] or []}


def claude_answer(question, ctx, history):
    ctx["watch_rows"] = watchlist_rows(ctx["watchlist"]) if ctx["watchlist"] else []
    prompt = f"Data (JSON):\n{json.dumps(compact_context(ctx))}\n\nQuestion: {question}"
    return analyst.ask_claude(prompt, 600, system=SYSTEM_PROMPT, history=history)


# --------------------------------------------------------------------- entry

def ask(question, history=None):
    """Answer one question. Returns {"answer", "source", "symbols", "notice"?}.
    Raises ValueError for an empty or over-long question."""
    if not isinstance(question, str) or not question.strip():
        raise ValueError("Type a question first.")
    question = question.strip()
    if len(question) > MAX_QUESTION_CHARS:
        raise ValueError(f"Questions are limited to {MAX_QUESTION_CHARS} characters.")
    history = clean_history(history)
    ctx = build_context(question, history)
    result = {"symbols": ctx["mentioned"]}
    if analyst.ai_enabled():
        try:
            result.update(answer=claude_answer(question, ctx, history), source="claude")
            return result
        except analyst.AIError as exc:
            result["notice"] = f"{exc} Showing the built-in analyst instead."
    result.update(answer=rule_based_answer(question, ctx), source="rule-based")
    return result
