-- name: totals
SELECT ROUND(SUM(value), 2) AS total_value,
       ROUND(SUM(cost), 2)  AS total_cost,
       ROUND(SUM(gain), 2)  AS total_gain
FROM position_summary;

-- name: losers
SELECT symbol FROM position_summary WHERE gain < 0 ORDER BY symbol;

-- name: ranked
SELECT symbol, ROUND(gain, 2) AS gain FROM position_summary ORDER BY gain DESC;

-- name: allocation
SELECT symbol,
       ROUND(100.0 * value / (SELECT SUM(value) FROM position_summary), 1) AS percent
FROM position_summary
ORDER BY percent DESC;
