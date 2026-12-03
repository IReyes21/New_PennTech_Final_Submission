"""PARADIGM: OBJECT-ORIENTED (Java)
java/Stock.java, Portfolio.java and PortfolioCli.java are compiled once with
javac and run as a separate program. Python sends the account as plain text
lines and reads the numbers Java computed. If Java is missing, the Python
Stock/Portfolio classes above give the same answers.
"""
import shutil
import subprocess
import threading

from penntech import config


class EngineError(Exception):
    """An external engine (Java or Racket) failed."""


_java_lock = threading.Lock()
_java_ready = None


def java_ready():
    """Compile the Java sources once; True when the Java engine can be used."""
    global _java_ready
    with _java_lock:
        if _java_ready is None:
            _java_ready = _compile_java()
        return _java_ready


def _compile_java():
    javac, java = shutil.which("javac"), shutil.which("java")
    sources = sorted(config.JAVA_DIR.glob("*.java"))
    if not (javac and java and sources):
        return False
    out = config.JAVA_DIR / "classes"
    marker = out / "PortfolioCli.class"
    try:
        if marker.exists() and all(marker.stat().st_mtime >= s.stat().st_mtime for s in sources):
            return True
        out.mkdir(exist_ok=True)
        done = subprocess.run([javac, "-d", str(out), *map(str, sources)],
                              capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return done.returncode == 0


def portfolio_to_java_input(portfolio):
    owner = " ".join(str(portfolio.owner).split())
    lines = [f"owner {owner}", f"cash {portfolio.cash!r}"]
    for stock in portfolio.stocks:
        lines.append(f"stock {stock.symbol} {int(stock.shares)} {stock.price!r} "
                     f"{stock.daily_change!r} {stock.avg_cost!r}")
    return "\n".join(lines) + "\n"


def parse_java_output(text):
    metrics = {"positions": {}}
    for line in text.splitlines():
        if line.startswith("pos "):
            _, symbol, value, cost, unrealized, daily, weight = line.split()
            metrics["positions"][symbol] = {
                "value": float(value), "cost": float(cost), "unrealized": float(unrealized),
                "daily_gain": float(daily), "weight": float(weight)}
        elif "=" in line:
            key, _, value = line.partition("=")
            if key != "owner":
                metrics[key] = float(value)
    needed = ("holdings_value", "cost", "daily_gain", "unrealized", "cash", "net_worth")
    if any(key not in metrics for key in needed):
        raise EngineError("Java returned an incomplete answer")
    return metrics


def java_portfolio_metrics(portfolio):
    if not java_ready():
        raise EngineError("Java is not available")
    try:
        done = subprocess.run(
            [shutil.which("java"), "-Xshare:auto", "-XX:TieredStopAtLevel=1",
             "-cp", str(config.JAVA_DIR / "classes"), "PortfolioCli"],
            input=portfolio_to_java_input(portfolio), capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise EngineError(f"Java could not run: {exc}") from None
    if done.returncode != 0:
        raise EngineError("Java rejected the portfolio")
    try:
        return parse_java_output(done.stdout)
    except ValueError:
        raise EngineError("Java returned an unreadable answer") from None


def python_portfolio_metrics(portfolio):
    """Same numbers as the Java program, from the Python classes (fallback)."""
    net = portfolio.net_worth()
    positions = {
        stock.symbol: {
            "value": stock.get_value(), "cost": stock.get_cost(),
            "unrealized": stock.get_unrealized_gain(), "daily_gain": stock.get_daily_gain(),
            "weight": stock.get_value() / net * 100 if net else 0.0}
        for stock in portfolio.stocks}
    return {"holdings_value": portfolio.total_value(), "cost": portfolio.total_cost(),
            "daily_gain": portfolio.total_gain(), "unrealized": portfolio.total_unrealized(),
            "cash": portfolio.cash, "net_worth": net, "positions": positions}


def portfolio_metrics(portfolio):
    """(metrics, engine): Java when available, otherwise the Python classes."""
    try:
        return java_portfolio_metrics(portfolio), "java"
    except EngineError:
        return python_portfolio_metrics(portfolio), "python-fallback"
