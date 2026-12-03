"""PARADIGM: OBJECT-ORIENTED  --  the account model
Data and the behaviour that belongs to it live together in classes.
"""

class Stock:
    def __init__(self, symbol, shares, price, daily_change, avg_cost=None):
        self.symbol = symbol
        self.shares = shares
        self.price = price
        self.daily_change = daily_change  # percent
        self.avg_cost = price if avg_cost is None else avg_cost
        self.live = True                  # False when valued without a fresh quote

    def get_value(self):
        return self.shares * self.price

    def get_cost(self):
        return self.shares * self.avg_cost

    def get_unrealized_gain(self):
        return self.get_value() - self.get_cost()

    def update_price(self, price, daily_change):
        """Replace the price with a fresh quote (daily_change is a percent)."""
        self.price = price
        self.daily_change = daily_change

    def get_daily_gain(self):
        """Dollar gain or loss today, derived from the daily percent change."""
        previous_price = self.price / (1 + self.daily_change / 100)
        return self.shares * (self.price - previous_price)


class Portfolio:
    def __init__(self, owner):
        self.owner = owner
        self.stocks = []
        self.cash = 0.0

    def add_stock(self, stock):
        self.stocks.append(stock)

    def total_value(self):
        total = 0
        for stock in self.stocks:
            total += stock.get_value()
        return total

    def total_cost(self):
        return sum(stock.get_cost() for stock in self.stocks)

    def total_gain(self):
        total = 0
        for stock in self.stocks:
            total += stock.get_daily_gain()
        return total

    def total_unrealized(self):
        return sum(stock.get_unrealized_gain() for stock in self.stocks)

    def net_worth(self):
        return self.cash + self.total_value()

    def refresh_prices(self, quotes):
        """Update holdings from {symbol: {"price": ..., "daily_change": ...}}."""
        for stock in self.stocks:
            quote = quotes.get(stock.symbol)
            if quote:
                stock.update_price(quote["price"], quote["daily_change"])
