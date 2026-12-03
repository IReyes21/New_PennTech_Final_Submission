"""The web application: Flask routes (a JSON API plus the single page in web/).
"""
import html
import math
import shutil
import sqlite3
from contextlib import closing

from flask import Flask, jsonify, request

from penntech import advisor, agents, config, ledger, market
from penntech.analyst import AIError, ai_commentary, ai_enabled, rule_based_summary
from penntech.dsl import DSLSyntaxError, stock_names
from penntech.indicators import analyze_symbol, chart_payload
from penntech.java_engine import java_ready
from penntech.logic import SIGNAL_TEXT, infer_signals
from penntech.market import RANGES, MarketDataError, normalize_symbol, search_symbols, summarize
from penntech.racket_engine import check_dsl_text, run_dsl_engine
from penntech import rules_dsl
from penntech.indicators import rsi
from penntech.samples import DEMO_ORDERS, SAMPLE_BY_SYMBOL
from penntech.screening import screen_with_sql
from penntech.workflow import research_workflow


app = Flask(__name__, static_folder=str(config.WEB_DIR), static_url_path="/static")

SIGNAL_LABELS = {
    "uptrend": ("Uptrend", "good"), "downtrend": ("Downtrend", "bad"),
    "oversold": ("Oversold (RSI)", "neutral"), "overbought": ("Overbought (RSI)", "neutral"),
    "near_high": ("Near period high", "neutral"), "high_volatility": ("High volatility", "bad"),
    "deep_drawdown": ("Deep drawdown", "bad"),
}


@app.after_request
def security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; script-src 'self'; "
        "style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'",
    )
    return response


def json_body():
    """JSON request body as a dict. Requiring a JSON content type also blocks
    simple cross-site form posts (browsers cannot send JSON cross-origin without
    a CORS preflight, which this app never grants)."""
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def live_watchlist(symbols):
    """Watchlist rows with live values; known sample symbols fall back to sample data."""
    histories = market.get_histories(symbols)
    rows = []
    for symbol in symbols:
        history = histories.get(symbol)
        if history is None:
            sample = SAMPLE_BY_SYMBOL.get(symbol)
            if sample:
                rows.append({**sample, "daily_change": None, "closes": [], "live": False})
            else:
                rows.append({"symbol": symbol, "price": None, "daily_change": None,
                             "return": None, "volume": None, "closes": [], "live": False})
            continue
        summary = summarize(history)
        rows.append({
            "symbol": symbol,
            "price": round(summary["price"], 2),
            "daily_change": round(summary["daily_change"], 2),
            "return": round(summary["return_30d"], 2),
            "volume": round(summary["volume_millions"], 2),
            "closes": [round(c, 2) for c in history["closes"][-30:]],
            "live": True,
        })
    return rows


def watchlist_symbols():
    with closing(ledger.connect()) as conn:
        return ledger.get_watchlist(conn)


def screenable(rows):
    return [row for row in rows if row["price"] is not None]


def number_arg(source, name, default):
    return float(source.get(name, default))


# ----------------------------------------------------------------------- pages

@app.route("/")
def dashboard():
    page = (config.WEB_DIR / "index.html").read_text(encoding="utf-8")
    return page.replace("__OWNER__", html.escape(config.OWNER))


@app.route("/health")
def health():
    """Cheap liveness/readiness check for load balancers and containers."""
    try:
        with closing(ledger.connect()) as conn:
            conn.execute("SELECT 1").fetchone()
        database = "ok"
    except sqlite3.Error:
        database = "error"
    body = {"status": "ok" if database == "ok" else "degraded", "version": config.VERSION,
            "database": database, "ai": "claude" if ai_enabled() else "rule-based",
            "engines": {"java": java_ready(), "racket": bool(shutil.which("racket") and config.RACKET_FILE.exists()),
                        "sql": f"sqlite {sqlite3.sqlite_version}"},
            "time": ledger.utc_now()}
    return jsonify(body), (200 if database == "ok" else 503)


# ------------------------------------------------------------------ market API

@app.route("/api/search")
def search():
    return jsonify({"results": search_symbols(request.args.get("q", ""))})


@app.route("/api/chart/<symbol>")
def chart(symbol):
    range_key = request.args.get("range", "6M").upper()
    if range_key not in RANGES:
        return jsonify({"error": f"range must be one of {', '.join(RANGES)}"}), 400
    try:
        symbol = normalize_symbol(symbol)
        history = market.get_history(symbol, RANGES[range_key][0])
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except MarketDataError as exc:
        return jsonify({"error": str(exc)}), 502
    return jsonify(chart_payload(symbol, range_key, history))


@app.route("/api/analysis/<symbol>")
def analysis(symbol):
    try:
        symbol = normalize_symbol(symbol)
        history = market.get_history(symbol, RANGES["6M"][0])
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except MarketDataError as exc:
        return jsonify({"error": str(exc)}), 502
    stats = chart_payload(symbol, "6M", history)["stats"]
    signals = infer_signals(symbol, stats)
    result = {
        "symbol": symbol,
        "stats": stats,
        "signals": [
            {"id": name, "label": SIGNAL_LABELS[name][0], "tone": SIGNAL_LABELS[name][1],
             "text": SIGNAL_TEXT[name]} for name in signals
        ],
        "summary": rule_based_summary(symbol, stats, signals),
        "ai": {"enabled": ai_enabled(), "model": config.AI_MODEL, "text": None, "error": None},
    }
    try:
        result["ai"]["text"] = ai_commentary(symbol, stats, signals)
    except AIError as exc:
        result["ai"]["error"] = str(exc)
    return jsonify(result)


@app.route("/api/analyze", methods=["POST"])
def analyze():
    data = json_body()
    try:
        symbol = normalize_symbol(data.get("symbol", "AAPL"))
        history = market.get_history(symbol)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except MarketDataError as exc:
        return jsonify({"error": str(exc)}), 502
    return jsonify(analyze_symbol(history))


# ------------------------------------------------------------- watchlist (SQL)

@app.route("/api/watchlist", methods=["GET", "POST"])
def watchlist():
    if request.method == "GET":
        return jsonify({"rows": live_watchlist(watchlist_symbols())})
    try:
        symbol = normalize_symbol(json_body().get("symbol"))
        market.get_history(symbol)  # only real, quotable tickers can be saved
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except MarketDataError as exc:
        return jsonify({"error": str(exc)}), 404
    with closing(ledger.connect()) as conn:
        if len(ledger.get_watchlist(conn)) >= config.MAX_WATCHLIST and symbol not in ledger.get_watchlist(conn):
            return jsonify({"error": f"Watchlist is limited to {config.MAX_WATCHLIST} symbols"}), 400
        with conn:
            conn.execute("INSERT OR IGNORE INTO watchlist (symbol, added) VALUES (?, ?)",
                         (symbol, ledger.utc_now()))
    return jsonify({"symbol": symbol})


@app.route("/api/watchlist/<symbol>", methods=["DELETE"])
def watchlist_remove(symbol):
    try:
        symbol = normalize_symbol(symbol)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    with closing(ledger.connect()) as conn, conn:
        conn.execute("DELETE FROM watchlist WHERE symbol = ?", (symbol,))
    return jsonify({"symbol": symbol})


# ----------------------------------------------------------- portfolio + trades

@app.route("/api/portfolio")
def portfolio_view():
    with closing(ledger.connect()) as conn:
        portfolio, realized, trades = ledger.build_portfolio(conn)
        activity = ledger.ledger_activity(conn)
    return jsonify({**ledger.portfolio_payload(portfolio, realized, trades), "activity": activity})


@app.route("/api/trade", methods=["POST"])
def trade():
    data = json_body()
    try:
        symbol = normalize_symbol(data.get("symbol"))
        history = market.get_history(symbol)
        if history["stale"]:
            return jsonify({"error": "Price data is stale right now, so orders are paused. Try again shortly."}), 503
        price = history["closes"][-1]
        with closing(ledger.connect()) as conn:
            placed = ledger.place_order(conn, symbol, data.get("side"), data.get("shares"), price)
    except ValueError as exc:  # includes OrderError
        return jsonify({"error": str(exc)}), 400
    except MarketDataError as exc:
        return jsonify({"error": str(exc)}), 502
    return jsonify({"trade": placed})


@app.route("/api/demo-portfolio", methods=["POST"])
def demo_portfolio():
    with closing(ledger.connect()) as conn:
        if ledger.load_trades(conn):
            return jsonify({"error": "The demo portfolio can only be loaded into an empty account."}), 409
        placed = []
        for symbol, shares in DEMO_ORDERS:
            try:
                price = market.get_history(symbol)["closes"][-1]
                placed.append(ledger.place_order(conn, symbol, "BUY", shares, price))
            except (MarketDataError, ValueError):
                continue
    if not placed:
        return jsonify({"error": "Market data is unavailable, so the demo portfolio could not be built."}), 502
    return jsonify({"trades": placed})


# ------------------------------------------------- screener, workflow, console

@app.route("/api/screener")
def screener():
    try:
        price_max = number_arg(request.args, "price_max", 100)
        return_min = number_arg(request.args, "return_min", 10)
        volume_min = number_arg(request.args, "volume_min", 1)
    except ValueError:
        return jsonify({"error": "price_max, return_min and volume_min must be numbers"}), 400
    rows = screenable(live_watchlist(watchlist_symbols()))
    return jsonify(screen_with_sql(rows, price_max, return_min, volume_min))


@app.route("/api/workflow", methods=["POST"])
def workflow():
    data = json_body()
    try:
        budget = number_arg(data, "budget", 1000)
        price_max = number_arg(data, "price_max", 100)
        return_min = number_arg(data, "return_min", 10)
        volume_min = number_arg(data, "volume_min", 1)
    except (TypeError, ValueError):
        return jsonify({"error": "budget, price_max, return_min and volume_min must be numbers"}), 400
    if not all(math.isfinite(x) for x in (budget, price_max, return_min, volume_min)):
        return jsonify({"error": "values must be finite numbers"}), 400
    if not 0 < budget <= 1_000_000_000:
        return jsonify({"error": "budget must be between 0 and 1,000,000,000"}), 400

    rows = screenable(live_watchlist(watchlist_symbols()))
    histories = market.get_histories([row["symbol"] for row in rows])
    with closing(ledger.connect()) as conn:
        current, _, _ = ledger.build_portfolio(conn)
    return jsonify(research_workflow(
        rows, histories, current, budget, price_max, return_min, volume_min
    ))


@app.route("/api/analyst/ask", methods=["POST"])
def analyst_ask():
    data = json_body()
    try:
        return jsonify(advisor.ask(data.get("question"), data.get("history")))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@app.route("/api/agents/dsl-builder", methods=["POST"])
def agent_dsl_builder():
    try:
        return jsonify(agents.build_dsl(json_body().get("request", "")))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@app.route("/api/rules", methods=["POST"])
def rules():
    program = json_body().get("program", "")
    if not isinstance(program, str) or not program.strip():
        return jsonify({"error": "program is required"}), 400
    if len(program) > config.MAX_EXPRESSION_CHARS:
        return jsonify({"error": f"program is limited to {config.MAX_EXPRESSION_CHARS} characters"}), 400
    try:
        rules_dsl.check_text(program)
    except (DSLSyntaxError, ValueError) as exc:
        return jsonify({"error": str(exc)}), 400
    rows = []
    for symbol, history in market.get_histories(watchlist_symbols()).items():
        if history is not None:
            summary = summarize(history)
            level = rsi(history["closes"])
            rows.append((symbol, round(summary["price"], 4), round(summary["return_30d"], 4),
                         round(level if level is not None else 50.0, 2)))
    if not rows:
        return jsonify({"error": "No live price data is available for your watchlist right now."}), 503
    lines, engine = rules_dsl.run_rules_engine(program, rows)
    return jsonify({"result": "\n".join(lines), "engine": engine,
                    "data": [{"symbol": s, "price": p, "return": r, "rsi": i} for s, p, r, i in rows]})


@app.route("/api/dsl", methods=["POST"])
def dsl():
    expression = json_body().get("expression", "")
    if not isinstance(expression, str) or not expression.strip():
        return jsonify({"error": "expression is required"}), 400
    if len(expression) > config.MAX_EXPRESSION_CHARS:
        return jsonify({"error": f"expression is limited to {config.MAX_EXPRESSION_CHARS} characters"}), 400

    try:
        forms = check_dsl_text(expression)
        symbols = [normalize_symbol(name) for name in stock_names(forms)]
    except (DSLSyntaxError, ValueError) as exc:
        return jsonify({"error": str(exc)}), 400

    quotes = []
    for symbol, history in market.get_histories(symbols or ["AAPL"]).items():
        if history is not None:
            summary = summarize(history)
            quotes.append((symbol, round(summary["price"], 4), round(summary["return_30d"], 4)))
    with closing(ledger.connect()) as conn:
        positions, _, _ = ledger.positions_from_trades(ledger.load_trades(conn))
    holdings = [(symbol, shares) for symbol, (shares, _) in positions.items()]
    lines, engine = run_dsl_engine(expression, quotes, holdings)
    return jsonify({"result": "\n".join(lines), "engine": engine})
