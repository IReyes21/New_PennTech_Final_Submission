"""AI AGENT  --  the DSL Racket Builder

Turns a plain-English request into a program in the finance DSLs, checks it, and hands
it to the Racket engine to run. (The free-form portfolio and stock Q&A lives in
advisor.py.)

It works offline with built-in rules. If ANTHROPIC_API_KEY is set, Claude writes the
program instead, but every DSL program is still checked by the same whitelist and
parser before it is shown, and AI output is never executed as code.
"""
import re

from penntech import analyst, config, rules_dsl
from penntech.dsl import DSLSyntaxError
from penntech.market import SYMBOL_PATTERN
from penntech.racket_engine import check_dsl_text

MAX_REQUEST_CHARS = 500

# ---------------------------------------------------------------------------- DSL builder

COMPANY_NAMES = {
    "apple": "AAPL", "microsoft": "MSFT", "nvidia": "NVDA", "tesla": "TSLA", "palantir": "PLTR",
    "google": "GOOGL", "alphabet": "GOOGL", "amazon": "AMZN", "meta": "META", "facebook": "META",
    "netflix": "NFLX", "sofi": "SOFI", "amd": "AMD", "intel": "INTC", "disney": "DIS",
}
KNOWN_TICKERS = set(COMPANY_NAMES.values()) | {"SPY", "QQQ", "JPM", "V", "KO"}
NOT_TICKERS = {"I", "A", "THE", "AND", "OF", "IF", "IS", "MY", "ME", "IN", "ON", "TO", "DSL", "USD", "US",
                "FOR", "AT", "IT", "OR", "AN", "BY", "HOW", "WHAT", "DO", "DID", "CAN", "GET", "SHOW", "ALL"}


def find_symbols(text):
    found = []
    for word in re.findall(r"\b[A-Za-z][A-Za-z0-9.\-]{0,9}\b", text):
        lower = word.lower()
        symbol = COMPANY_NAMES.get(lower)
        if symbol is None and lower.upper() in KNOWN_TICKERS:
            symbol = lower.upper()
        if symbol is None and word.isupper() and word not in NOT_TICKERS and len(word) <= 5 \
                and SYMBOL_PATTERN.match(word):
            symbol = word
        if symbol and symbol not in found:
            found.append(symbol)
    return found[:5]


_SCREEN_WORDS = re.compile(r"\b(screen|find|which stocks|filter|stocks (?:under|below|over|above|with)|rsi|oversold|overbought)\b")


def build_screen_rules(request):
    """Plain English screening request -> DSL_2 program, or None if it is not a screening request."""
    text = request.lower().replace(",", "")
    if not _SCREEN_WORDS.search(text) or re.search(r"\bprofit\b", text):
        return None
    number = r"\$?\s*(\d+(?:\.\d+)?)"
    parts, steps = [], []

    def add(pattern, condition, why):
        match = re.search(pattern, text)
        if match:
            parts.append(condition.format(float(match.group(1))))
            steps.append(why.format(float(match.group(1))))

    add(r"(?:price|cost|priced)?\s*(?:under|below|less than|cheaper than)\s*" + number + r"(?!\s*(?:%|percent))(?!.*rsi)",
        "(price-under {:g})", "Price must be under ${:g}.")
    add(r"(?:price|priced)\s*(?:over|above|more than)\s*" + number, "(price-over {:g})", "Price must be over ${:g}.")
    add(r"return\s*(?:over|above|more than|greater than)\s*" + number, "(return-over {:g})", "30-day return must be over {:g}%.")
    add(r"return\s*(?:under|below|less than)\s*" + number, "(return-under {:g})", "30-day return must be under {:g}%.")
    add(r"rsi\s*(?:under|below|less than)\s*" + number, "(rsi-under {:g})", "RSI must be under {:g}.")
    add(r"rsi\s*(?:over|above|more than)\s*" + number, "(rsi-over {:g})", "RSI must be over {:g}.")
    if "oversold" in text and not any("rsi-under" in p for p in parts):
        parts.append("(rsi-under 30)"); steps.append("Oversold means RSI under 30.")
    if "overbought" in text and not any("rsi-over" in p for p in parts):
        parts.append("(rsi-over 70)"); steps.append("Overbought means RSI over 70.")
    if not parts:
        return None
    condition = parts[0] if len(parts) == 1 else "(and " + " ".join(parts) + ")"
    expression = f'(rule "my-rule" {condition})\n(screen "my-rule")'
    return expression, [{"code": expression.splitlines()[0], "why": " ".join(steps)},
                        {"code": '(screen "my-rule")', "why": "List the watchlist stocks that pass the rule."}], []


def build_dsl_rules(request):
    """Plain English -> (expression, steps). Raises ValueError when nothing can be built."""
    text = request.lower()
    symbols = find_symbols(request)
    wants = []
    if re.search(r"\b(price|cost|quote|trading at|worth per|how much is)\b", text):
        wants.append("price")
    if re.search(r"\b(own|owned|hold|holding|holdings|shares|position|have)\b", text):
        wants.append("position")
    if re.search(r"\b(return|performance|perform|gain|gained|lost|change|changed|up|down|month|week|year|days?)\b", text):
        wants.append("return")
    amount = re.search(r"\$?\s*(\d[\d,]*(?:\.\d+)?)\s*(?:dollars|usd|\$)?", text)
    percent = re.search(r"(\d+(?:\.\d+)?)\s*(?:%|percent)", text)
    profit_words = re.search(r"\b(profit|invest|grow|grows|growth|earn|made|make)\b", text)
    notes, forms = [], []
    if profit_words and percent:
        pct = percent.group(1)
        money = None
        for m in re.finditer(r"\$?\s*(\d[\d,]*(?:\.\d+)?)", text):
            if m.group(1) != pct or m.start() != percent.start():
                value = m.group(1).replace(",", "")
                if "%" not in text[m.end():m.end() + 2] and "percent" not in text[m.end():m.end() + 9]:
                    money = value
                    break
        if money is None and amount:
            money = amount.group(1).replace(",", "")
        if money:
            forms.append(("profit", f"(profit {float(money):g} {float(pct):g}%)",
                          f"Profit on ${float(money):,.2f} if it grows {float(pct):g}%."))
            wants = [w for w in wants if w == "price"] if symbols else []
    if forms and not wants:
        symbols = []          # a pure profit question needs no stock
    if not symbols and not forms:
        raise ValueError("Mention a stock (for example AAPL or Tesla) or a profit question like "
                         "'profit on $1000 at 15%'.")
    if not wants and symbols and not forms:
        wants = ["price"]
        notes.append("You did not say what to look up, so I asked for the price.")
    for symbol in symbols:
        forms.append(("stock", f'(stock "{symbol}")', f"Select {symbol}."))
        for want in wants:
            if want == "price":
                forms.append(("price", "(price)", f"Show {symbol}'s live price."))
            elif want == "position":
                forms.append(("position", "(position)", f"Show how many {symbol} shares you hold and their value."))
            elif want == "return":
                forms.append(("return", "(return 30)", f"Show {symbol}'s 30-day return."))
        if "return" in wants and not re.search(r"\b30\b|\bmonth\b", text):
            notes.append("The DSL only supports the 30-day return, so I used 30 days.")
    seen, ordered = set(), []
    for kind, code, why in forms:
        key = (kind, code)
        if kind != "stock" and key in seen and len(symbols) <= 1:
            continue
        seen.add(key)
        ordered.append((code, why))
    expression = "\n".join(code for code, _ in ordered)
    steps = [{"code": code, "why": why} for code, why in ordered]
    return expression, steps, list(dict.fromkeys(notes))


def build_dsl(request):
    request = (request or "").strip()
    if not request:
        raise ValueError("request is required")
    if len(request) > MAX_REQUEST_CHARS:
        raise ValueError(f"request is limited to {MAX_REQUEST_CHARS} characters")
    screening = build_screen_rules(request)
    dsl = 2 if screening else 1
    expression, steps, notes = screening or build_dsl_rules(request)
    source = "rules"
    if analyst.ai_enabled():
        prompt = (
            "Write a program in this tiny finance DSL for the request. Reply with ONLY the program, "
            "one form per line, no explanation, no code fences.\n"
            + ("Forms: (rule \"name\" CONDITION) then (screen \"name\"). Conditions: (price-under N) "
               "(price-over N) (return-under N) (return-over N) (rsi-under N) (rsi-over N) (and C ...) (or C ...) (not C).\n"
               if dsl == 2 else
               "Forms: (stock \"TICKER\") selects a stock; "
               "(price); (position); (return 30) is the only supported return period; (profit AMOUNT PERCENT%).\n") +
            f"Request: {request}"
        )
        try:
            candidate = analyst.ask_claude(prompt, 150).strip().strip("`").strip()
            (rules_dsl.check_text if dsl == 2 else check_dsl_text)(candidate)   # whitelist + parse
            if candidate and len(candidate) <= config.MAX_EXPRESSION_CHARS:
                expression, source = candidate, "claude"
                steps = [{"code": line, "why": ""} for line in candidate.splitlines() if line.strip()]
        except (analyst.AIError, DSLSyntaxError, ValueError):
            pass
    return {"expression": expression, "steps": steps, "notes": notes, "source": source, "dsl": dsl}
