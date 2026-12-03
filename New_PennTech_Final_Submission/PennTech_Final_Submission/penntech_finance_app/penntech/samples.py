"""Sample data: the demo portfolio orders and the fallback watchlist values.
"""

# Starting point for the "Load demo portfolio" button.
DEMO_ORDERS = (("AAPL", 10), ("MSFT", 5), ("NVDA", 8))

# Sample values used when live data is unavailable (offline demo / outages).
SAMPLE_STOCKS = [
    {"symbol": "AMD", "price": 82.41, "return": 14.2, "volume": 42},
    {"symbol": "SOFI", "price": 18.32, "return": 21.7, "volume": 31},
    {"symbol": "PLTR", "price": 92.15, "return": 18.4, "volume": 27},
    {"symbol": "AAPL", "price": 255.42, "return": 7.4, "volume": 58},
]
SAMPLE_BY_SYMBOL = {row["symbol"]: row for row in SAMPLE_STOCKS}
