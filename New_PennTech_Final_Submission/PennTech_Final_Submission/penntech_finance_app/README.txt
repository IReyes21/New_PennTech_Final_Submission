PENNTECH FINANCE
Human expertise + AI for investors, traders and financial institutions.

ONE PROGRAM, FOUR LANGUAGES - each used for its paradigm
  Python  (imperative)      penntech/ - web server, market data, step-by-step
                            indicators (moving average, RSI, drawdown), orchestration
  Java    (object-oriented) java/Stock.java, Portfolio.java, PortfolioCli.java
                            Python sends the account to Java; Java computes net worth,
                            cost basis, profit/loss and allocation.
  Racket  (functional)      racket/DSL_1.rkt - finance query DSL, and racket/DSL_2.rkt -
                            screening rules DSL (pure functions, immutable context).
                            DSL_1: Analyst console and Idea finder. DSL_2: Screening rules.
  SQL     (declarative)     sql/schema.sql (ledger, watchlist, net_positions view),
                            sql/screener.sql, screener_explain.sql, screener_table.sql,
                            sql/ledger_summary.sql - run in SQLite.
  Logic rules               a small Prolog-style engine (in Python) decides buy signals.
  Cybersecurity layer       ticker validation, parameterized SQL, input limits, security
                            headers, JSON-only writes, DSL text whitelist.

REQUIREMENTS
  Python 3.10+          pip install -r requirements.txt
  Java JDK 11+          (javac and java on PATH)  - download from adoptium.net
  Racket                (racket on PATH)          - download from racket-lang.org
  If Java or Racket is missing the app still runs with built-in Python versions of the
  same logic and shows which engine answered (sidebar footer, Positions card, console).

RUN
  python penntech_finance.py        -> http://127.0.0.1:5000
  The first run compiles the Java files into java/classes automatically.
  python penntech_finance.py --demo (offline text demo; engine shown in brackets)
  python -m unittest -v             (offline tests; real Java/Racket tests run if installed)

WHERE THINGS ARE
  penntech_finance.py   start here (thin entry point; gunicorn uses penntech_finance:app)
  penntech/
    config.py           settings, paths, SQL file loader
    market.py           Yahoo Finance data, cache, ticker search and validation
    indicators.py       moving averages, RSI, volatility, drawdown, chart data
    models.py           Stock and Portfolio classes (Python side of the OOP model)
    java_engine.py      talks to the Java program, Python fallback
    ledger.py           SQLite paper-trading ledger, orders, positions
    dsl.py              Python evaluator for the finance DSL (functional)
    racket_engine.py    runs racket/DSL_1.rkt, falls back to dsl.py
    screening.py        SQL stock screener and explanations
    logic.py            Prolog-style rules for buy signals and technical signals
    analyst.py          one-click stock summary plus the shared Claude helper
    rules_dsl.py        runs DSL_2.rkt (Python fallback in the same functional style)
    advisor.py          the AI analyst chat: any question about your portfolio or a stock
    agents.py           the DSL Racket Builder agent (plain English -> DSL program)
    workflow.py         the pipeline that chains all paradigms together
    samples.py, demo.py sample data and the offline --demo
    app.py              Flask routes (the JSON API)
  web/                  index.html, style.css, app.js (the page the browser shows)
  tests/                one test file per module; helpers.py has fakes
  java/ racket/ sql/    the Java, Racket and SQL sources
  audit/original/       the original AI-generated code kept for the Paradigm Audit
                        (tests/test_audit.py proves the corrected code behaves the same)

THE RACKET FILES ALONE
  Open racket/DSL_1.rkt or racket/DSL_2.rkt in DrRacket and press Run for a demo.
  raco test racket/DSL_1.rkt racket/DSL_2.rkt   runs the rackunit tests inside each file.
  DSL_2 forms: (rule "n" COND) (rules) (screen "n") (explain "AAPL" "n")
  Expressions: (market ...) (holdings ...) (stock "AAPL") (price) (position)
               (return 30) (profit 1000 15%)

THE JAVA FILES ALONE
  cd java && javac *.java
  printf 'cash 500\nstock AAPL 10 120 0 100\n' | java PortfolioCli

FEATURES
  AI analyst page: a chat where you type any question about your portfolio or any stock
  ("How am I doing?", "Compare AAPL and MSFT", "What if I buy 10 shares of TSLA?", "What is RSI?").
  It reads your SQL ledger, watchlist and live prices. Built-in rules answer offline; with
  ANTHROPIC_API_KEY set, Claude answers from the same facts. It never places orders.
  DSL builder page: plain English -> finance DSL program -> run with the Racket engine.
  Stock research (search any ticker, price chart 1M-5Y, SMA/RSI/volatility/drawdown),
  one-click stock summary (rule-based; adds Claude commentary if ANTHROPIC_API_KEY is set),
  paper trading with a persistent SQLite ledger, dashboard, idea finder.

CLOUD / DEVOPS
  Environment variables: PENNTECH_DB, PENNTECH_OWNER, ANTHROPIC_API_KEY,
  PENNTECH_AI_MODEL, HOST, PORT.   GET /health shows status and which engines are on.
  docker build -t penntech-finance .
  docker run -p 8000:8000 -v penntech-data:/data penntech-finance
  .github/workflows/ci.yml installs Java and Racket, runs the tests, builds the image.

NOTES
  Data is Yahoo Finance via yfinance: delayed, educational use only. Not investment
  advice. Orders are simulated; no real money moves.
