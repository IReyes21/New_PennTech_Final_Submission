/** Tiny test runner (no libraries needed). Exits with code 1 if any check fails. */
public class PortfolioTest {
    private static int failures = 0;

    private static void check(String name, boolean ok) {
        System.out.println((ok ? "PASS " : "FAIL ") + name);
        if (!ok) failures++;
    }

    private static boolean near(double a, double b) { return Math.abs(a - b) < 0.005; }

    private static Portfolio sample() {
        Portfolio p = new Portfolio("Demo");
        p.add(new StockHolding("AAPL", 10, 200.00, 255.42));
        p.add(new StockHolding("MSFT", 5, 400.00, 420.00));
        p.add(new StockHolding("AMD", 20, 90.00, 82.41));
        p.add(new StockHolding("SOFI", 100, 12.00, 18.32));
        p.add(new CashAccount(5000.00));
        return p;
    }

    public static void main(String[] args) {
        Portfolio p = sample();
        check("net worth includes cash", near(p.netWorth(), 13134.40));
        check("total gain ignores cash", near(p.totalGain(), 1134.40));
        check("losers lists only AMD", p.losers().equals(java.util.List.of("AMD")));

        StockHolding amd = new StockHolding("AMD", 20, 90.00, 82.41);
        amd.updatePrice(100.00);
        check("updatePrice changes value", near(amd.getValue(), 2000.00));
        check("polymorphism: Asset reference uses StockHolding value",
              near(((Asset) amd).getGain(), 200.00));

        boolean rejected = false;
        try { new StockHolding("BAD", 0, 1, 1); } catch (IllegalArgumentException e) { rejected = true; }
        check("constructor rejects zero shares (encapsulation)", rejected);

        boolean immutable = false;
        try { p.getAssets().add(new CashAccount(1)); } catch (UnsupportedOperationException e) { immutable = true; }
        check("asset list cannot be changed from outside", immutable);

        System.out.println(failures == 0 ? "ALL PASSED" : failures + " FAILED");
        if (failures > 0) System.exit(1);
    }
}
