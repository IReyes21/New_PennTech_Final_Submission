public class PortfolioDemo {
    public static void main(String[] args) {
        Portfolio p = new Portfolio("Demo");
        p.add(new StockHolding("AAPL", 10, 200.00, 255.42));
        p.add(new StockHolding("MSFT", 5, 400.00, 420.00));
        p.add(new StockHolding("AMD", 20, 90.00, 82.41));
        p.add(new StockHolding("SOFI", 100, 12.00, 18.32));
        p.add(new CashAccount(5000.00));
        System.out.println("OBJECT-ORIENTED PROTOTYPE (Java)");
        System.out.printf("net worth  %,10.2f%n", p.netWorth());
        System.out.printf("total gain %,10.2f%n", p.totalGain());
        System.out.println("losing: " + p.losers());
    }
}
