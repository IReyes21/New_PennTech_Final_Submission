import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/** Composition: a Portfolio HAS Assets. Polymorphism: it treats every Asset the same way. */
public class Portfolio {
    private final String owner;
    private final List<Asset> assets = new ArrayList<>();

    public Portfolio(String owner) { this.owner = owner; }

    public void add(Asset asset) {
        if (asset == null) throw new IllegalArgumentException("asset is required");
        assets.add(asset);
    }

    public double netWorth() {
        double total = 0;
        for (Asset asset : assets) total += asset.getValue();   // dynamic dispatch
        return total;
    }

    public double totalGain() {
        double total = 0;
        for (Asset asset : assets) total += asset.getGain();
        return total;
    }

    public List<String> losers() {
        List<String> names = new ArrayList<>();
        for (Asset asset : assets) if (asset.getGain() < 0) names.add(asset.getName());
        return names;
    }

    public String getOwner() { return owner; }
    public List<Asset> getAssets() { return Collections.unmodifiableList(assets); }
}
