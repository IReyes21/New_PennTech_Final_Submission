-- For every watchlist stock: did it pass each part of the screening rule?
-- (1 = passed, 0 = failed). Used to explain why a stock was left out.
SELECT symbol, price, return_percent, volume_millions,
       price < ?           AS price_ok,
       return_percent > ?  AS return_ok,
       volume_millions > ? AS volume_ok
FROM stocks
ORDER BY symbol;
