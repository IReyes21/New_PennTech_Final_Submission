-- PROTOTYPE 4 - DECLARATIVE PARADIGM (SQL)
-- Declarative style = describe WHAT result you want; the database decides HOW.
-- There are no loops and no step-by-step instructions below, only descriptions.

CREATE TABLE holdings (
    symbol    TEXT PRIMARY KEY,
    shares    INTEGER NOT NULL CHECK (shares > 0),
    avg_cost  REAL    NOT NULL CHECK (avg_cost >= 0),
    price     REAL    NOT NULL CHECK (price >= 0)
);

INSERT INTO holdings VALUES
    ('AAPL', 10, 200.00, 255.42),
    ('MSFT', 5, 400.00, 420.00),
    ('AMD', 20, 90.00, 82.41),
    ('SOFI', 100, 12.00, 18.32);

-- A VIEW is a named, reusable description of a result.
CREATE VIEW position_summary AS
SELECT symbol,
       shares * price             AS value,
       shares * avg_cost          AS cost,
       shares * price - shares * avg_cost AS gain
FROM holdings;
