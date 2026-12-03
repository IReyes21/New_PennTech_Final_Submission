"""PennTech Finance -- a modern financial analytics and paper-trading platform.

Human expertise + AI, in one program that really uses four languages, each for
the paradigm it is best at:

  Python (imperative)    this file: the web server, market data, step-by-step
                         indicators (moving average, RSI, drawdown), orchestration
  Java (object-oriented) java/*.java: Stock and Portfolio classes compute net
                         worth, cost basis, profit/loss and allocation. Python
                         sends the account to the Java program and reads results.
  Racket (functional)    racket/DSL_1.rkt: the finance DSL, evaluated by
                         pure functions over immutable data. Python runs it for
                         the Analyst console and the Idea finder.
  SQL (declarative)      sql/*.sql: the ledger schema and view, the watchlist,
                         the screener rule and the ledger summary run in SQLite.

Features: stock search with price charts, AI analyst (rule-based signals plus
optional Claude commentary), a persistent paper-trading ledger, dashboard, idea
finder, cloud-ready config (/health, Dockerfile) and an automated test suite.

If Java or Racket is not installed, the app keeps working with built-in Python
versions of the same logic and tells you which engine answered (see /health).

Run locally:   python penntech_finance.py        -> http://127.0.0.1:5000
Production:    gunicorn penntech_finance:app      (see Dockerfile)
Offline demo:  python penntech_finance.py --demo
Tests:         python -m unittest -v

Market data comes from Yahoo Finance (via yfinance), is usually delayed, and is
for educational use only. Nothing here is investment advice. Orders are paper
(simulated) orders; no real money moves.

The code is split into modules, one per job (see README.txt).
"""


