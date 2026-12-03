-- PennTech Finance ledger (declarative paradigm).
-- The account is never stored as a balance: every order is one row in `trades`,
-- and cash, positions and profit are derived from that history.
CREATE TABLE IF NOT EXISTS trades (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    ts     TEXT    NOT NULL,
    symbol TEXT    NOT NULL,
    side   TEXT    NOT NULL CHECK (side IN ('BUY', 'SELL')),
    shares INTEGER NOT NULL CHECK (shares > 0),
    price  REAL    NOT NULL CHECK (price > 0)
);

CREATE TABLE IF NOT EXISTS watchlist (
    symbol TEXT PRIMARY KEY,
    added  TEXT NOT NULL
);

-- Net shares and money in/out per symbol, computed by the database.
CREATE VIEW IF NOT EXISTS net_positions AS
SELECT symbol,
       SUM(CASE side WHEN 'BUY'  THEN shares ELSE -shares END)       AS shares,
       SUM(CASE side WHEN 'BUY'  THEN shares * price ELSE 0 END)     AS bought,
       SUM(CASE side WHEN 'SELL' THEN shares * price ELSE 0 END)     AS sold,
       COUNT(*)                                                      AS orders
FROM trades
GROUP BY symbol;
