-- The screening rule: say WHAT you want, SQLite decides how to find it.
SELECT symbol, price, return_percent, volume_millions
FROM stocks
WHERE price < ?
  AND return_percent > ?
  AND volume_millions > ?
ORDER BY return_percent DESC;
