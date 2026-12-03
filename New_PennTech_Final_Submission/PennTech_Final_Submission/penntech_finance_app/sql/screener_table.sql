-- Working table the screener rule runs against (filled from the live watchlist).
CREATE TABLE stocks (
    symbol          TEXT,
    price           REAL,
    return_percent  REAL,
    volume_millions REAL
);
