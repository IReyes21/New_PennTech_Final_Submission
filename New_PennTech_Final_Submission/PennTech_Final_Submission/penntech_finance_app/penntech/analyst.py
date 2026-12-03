"""AI ANALYST  --  explains the numbers in plain language
The rule-based summary always works offline. If ANTHROPIC_API_KEY is set, the
computed figures (never raw user text) are also sent to Claude for a short
commentary. AI output is shown as text only and is never executed.
"""
import json
import os
import urllib.error
import urllib.request

from penntech import config
from penntech.logic import SIGNAL_TEXT


class AIError(Exception):
    """The AI service could not be used."""


def rule_based_summary(symbol, stats, signals):
    parts = [
        f"{symbol} is at ${stats['price']:,.2f}, {stats['change_pct']:+.2f}% on the day "
        f"and {stats['period_return']:+.2f}% over the past 6 months."
    ]
    parts += [SIGNAL_TEXT[name] for name in signals]
    if not signals:
        parts.append("No strong technical signal is active right now.")
    parts.append("This is an automated, educational summary of price data, not investment advice.")
    return " ".join(parts)


def ai_enabled():
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


def ai_commentary(symbol, stats, signals):
    """Short commentary from Claude, or None when no API key is configured."""
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        return None
    prompt = (
        "You are a careful markets analyst writing for a retail investor. Using ONLY the "
        "figures below, write 3 to 4 plain-language sentences about what the data suggests "
        "and what is uncertain. Do not give investment advice or price predictions.\n"
        f"Ticker: {symbol}\nFigures: {json.dumps(stats)}\nActive signals: {', '.join(signals) or 'none'}"
    )
    return ask_claude(prompt, 300)


def ask_claude(prompt, max_tokens, system=None, history=None):
    """Send a prompt (optionally with a system prompt and earlier turns) to Claude and
    return the text. `history` is a list of {"role": "user"|"assistant", "content": str}.
    Raises AIError on any failure."""
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise AIError("No API key is configured.")
    messages = list(history or []) + [{"role": "user", "content": prompt}]
    payload = {"model": config.AI_MODEL, "max_tokens": max_tokens, "messages": messages}
    if system:
        payload["system"] = system
    request_object = urllib.request.Request(
        "https://api.anthropic.com/v1/messages",
        data=json.dumps(payload).encode("utf-8"),
        headers={"content-type": "application/json", "x-api-key": key,
                 "anthropic-version": "2023-06-01"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request_object, timeout=20) as response:
            body = json.load(response)
    except (urllib.error.URLError, TimeoutError, ValueError):
        raise AIError("The AI service is unavailable right now.") from None
    text = "".join(
        block.get("text", "") for block in body.get("content", []) if block.get("type") == "text"
    ).strip()
    if not text:
        raise AIError("The AI service returned an empty answer.")
    return text
