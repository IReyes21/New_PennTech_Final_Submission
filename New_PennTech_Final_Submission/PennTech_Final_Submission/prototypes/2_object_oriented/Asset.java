/** Abstraction: anything the portfolio owns has a name, a value and a cost. */
public abstract class Asset {
    private final String name;

    protected Asset(String name) {
        this.name = name;
    }

    public String getName() { return name; }
    public abstract double getValue();
    public abstract double getCost();

    public double getGain() { return getValue() - getCost(); }
}
