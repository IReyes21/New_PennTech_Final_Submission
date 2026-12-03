import java.util.ArrayList;
import java.util.List;

/** The account: cash plus a list of Stock objects (object-oriented paradigm). */
public class Portfolio {
    private final String owner;
    private double cash;
    private final List<Stock> stocks = new ArrayList<>();

    public Portfolio(String owner) {
        this.owner = owner;
    }

    public void addStock(Stock stock) { stocks.add(stock); }
    public void setCash(double cash) { this.cash = cash; }

    public double totalValue() {
        double total = 0;
        for (Stock stock : stocks) {
            total += stock.getValue();
        }
        return total;
    }

    public double totalCost() {
        double total = 0;
        for (Stock stock : stocks) {
            total += stock.getCost();
        }
        return total;
    }

    public double totalGain() {
        double total = 0;
        for (Stock stock : stocks) {
            total += stock.getDailyGain();
        }
        return total;
    }

    public double totalUnrealized() {
        return totalValue() - totalCost();
    }

    public double netWorth() { return cash + totalValue(); }

    public String getOwner() { return owner; }
    public double getCash() { return cash; }
    public List<Stock> getStocks() { return stocks; }
}
