/** Inheritance: a stock is an Asset. Encapsulation: fields are private and validated. */
public class StockHolding extends Asset {
    private final int shares;
    private final double avgCost;
    private double price;

    public StockHolding(String symbol, int shares, double avgCost, double price) {
        super(symbol);
        if (shares <= 0) throw new IllegalArgumentException("shares must be positive");
        if (avgCost < 0 || price < 0) throw new IllegalArgumentException("prices cannot be negative");
        this.shares = shares;
        this.avgCost = avgCost;
        this.price = price;
    }

    public void updatePrice(double newPrice) {
        if (newPrice < 0) throw new IllegalArgumentException("prices cannot be negative");
        this.price = newPrice;
    }

    @Override public double getValue() { return shares * price; }
    @Override public double getCost() { return shares * avgCost; }
    public int getShares() { return shares; }
    public double getPrice() { return price; }
}
