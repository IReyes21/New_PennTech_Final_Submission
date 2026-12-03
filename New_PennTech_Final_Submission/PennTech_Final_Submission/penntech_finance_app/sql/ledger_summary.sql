-- Activity per symbol, straight from the ledger view.
SELECT symbol, shares, orders, ROUND(bought, 2) AS bought, ROUND(sold, 2) AS sold
FROM net_positions
ORDER BY symbol;
