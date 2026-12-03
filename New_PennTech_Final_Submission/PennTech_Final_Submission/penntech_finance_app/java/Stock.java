/** One holding in the account (object-oriented paradigm). */
public class Stock {
    private final String symbol;
    private final int shares;
    private double price;
    private double dailyChange;     // percent
    private final double avgCost;   // average price paid per share

    public Stock(String symbol, int shares, double price, double dailyChange, double avgCost) {
        this.symbol = symbol;
        this.shares = shares;
        this.price = price;
        this.dailyChange = dailyChange;
        this.avgCost = avgCost;
    }

    public double getValue() {
        return shares * price;
    }

    public double getCost() {
        return shares * avgCost;
    }

    public double getUnrealizedGain() {
        return getValue() - getCost();
    }

    public void updatePrice(double price, double dailyChange) {
        this.price = price;
        this.dailyChange = dailyChange;
    }

    /** Dollar gain or loss today, derived from the daily percent change. */
    public double getDailyGain() {
        double previousPrice = price / (1 + dailyChange / 100);
        return shares * (price - previousPrice);
    }

    public String getSymbol() { return symbol; }
    public int getShares() { return shares; }
    public double getPrice() { return price; }
    public double getDailyChange() { return dailyChange; }
    public double getAvgCost() { return avgCost; }
}
