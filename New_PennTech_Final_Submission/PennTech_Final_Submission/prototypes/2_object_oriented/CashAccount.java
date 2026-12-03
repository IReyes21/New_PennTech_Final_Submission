/** A second kind of Asset. Cash is worth what it is; it never gains or loses. */
public class CashAccount extends Asset {
    private final double balance;

    public CashAccount(double balance) {
        super("CASH");
        if (balance < 0) throw new IllegalArgumentException("balance cannot be negative");
        this.balance = balance;
    }

    @Override public double getValue() { return balance; }
    @Override public double getCost() { return balance; }
}
