"""OFFLINE DEMO  (python penntech_finance.py --demo)  -- no network needed
"""
from datetime import datetime, timedelta

from penntech.models import Portfolio, Stock
from penntech.samples import SAMPLE_STOCKS
from penntech.workflow import research_workflow


def demo_history(symbol, price, daily_step):
    """Synthetic 40-day history ending at `price` (rising if daily_step > 0)."""
    closes = [price - daily_step * (39 - i) for i in range(40)]
    start = datetime(2026, 9, 1)
    return {
        "symbol": symbol, "closes": closes, "stale": False, "volume_millions": 10.0,
        "volumes": [10_000_000.0] * 40,
        "dates": [(start + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(40)],
    }


def demo():
    print("PennTech Finance -- Idea Finder on sample data (engine in brackets)\n")
    current = Portfolio("Demo")
    current.add_stock(Stock("AAPL", 10, 255.42, 1.83))
    current.add_stock(Stock("PLTR", 3, 92.15, 0.5))   # already held, so the rules skip it
    steps = {"AMD": 0.3, "SOFI": 0.1, "PLTR": 0.4, "AAPL": 0.5}
    histories = {r["symbol"]: demo_history(r["symbol"], r["price"], steps[r["symbol"]])
                 for r in SAMPLE_STOCKS}
    result = research_workflow(SAMPLE_STOCKS, histories, current, 1000, 100, 10, 1)
    for number, st in enumerate(result["stages"], start=1):
        engine = f" [{st['engine']}]" if st.get("engine") else ""
        print(f"{number}. {st['paradigm']}{engine} - {st['title']}")
        for line in st["lines"]:
            print("   " + line)
        print()

