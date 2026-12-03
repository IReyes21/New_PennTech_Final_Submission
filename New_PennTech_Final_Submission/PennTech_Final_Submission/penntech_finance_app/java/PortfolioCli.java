import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.Locale;

/**
 * Bridge between the Python web app and the Java object model.
 *
 * Input (stdin), one line each:
 *   owner <name>
 *   cash <amount>
 *   stock <SYMBOL> <shares> <price> <dailyChangePercent> <avgCost>
 *
 * Output (stdout):
 *   holdings_value=...  cost=...  daily_gain=...  unrealized=...  cash=...  net_worth=...
 *   pos <SYMBOL> <value> <cost> <unrealized> <dailyGain> <weightPercent>
 */
public class PortfolioCli {
    public static void main(String[] args) throws IOException {
        Locale.setDefault(Locale.ROOT);
        Portfolio portfolio = new Portfolio("");
        String owner = "";
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
        String line;
        try {
            while ((line = in.readLine()) != null) {
                line = line.trim();
                if (line.isEmpty()) continue;
                String[] p = line.split("\\s+", 2);
                switch (p[0]) {
                    case "owner":
                        owner = p.length > 1 ? p[1] : "";
                        break;
                    case "cash":
                        portfolio.setCash(Double.parseDouble(p[1]));
                        break;
                    case "stock": {
                        String[] f = p[1].split("\\s+");
                        portfolio.addStock(new Stock(f[0], Integer.parseInt(f[1]),
                                Double.parseDouble(f[2]), Double.parseDouble(f[3]),
                                Double.parseDouble(f[4])));
                        break;
                    }
                    default:
                        throw new IllegalArgumentException("unknown line: " + p[0]);
                }
            }
        } catch (RuntimeException e) {
            System.err.println("error: " + e.getMessage());
            System.exit(2);
        }
        double net = portfolio.netWorth();
        System.out.println("owner=" + owner);
        System.out.println("holdings_value=" + portfolio.totalValue());
        System.out.println("cost=" + portfolio.totalCost());
        System.out.println("daily_gain=" + portfolio.totalGain());
        System.out.println("unrealized=" + portfolio.totalUnrealized());
        System.out.println("cash=" + portfolio.getCash());
        System.out.println("net_worth=" + net);
        for (Stock s : portfolio.getStocks()) {
            double weight = net != 0 ? s.getValue() / net * 100 : 0.0;
            System.out.println("pos " + s.getSymbol() + " " + s.getValue() + " " + s.getCost() + " "
                    + s.getUnrealizedGain() + " " + s.getDailyGain() + " " + weight);
        }
    }
}
