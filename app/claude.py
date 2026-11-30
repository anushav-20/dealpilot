"""Claude wrapper that reports token usage (for cost tracking). Offline fallback returns None."""
import json
import re

from .config import settings

# USD per 1M tokens (input, output) – adjust to your pricing.
PRICE = (3.0, 15.0)


def usage_cost(inp: int, out: int) -> float:
    return round((inp * PRICE[0] + out * PRICE[1]) / 1_000_000, 6)


def _client():
    import anthropic

    return anthropic.Anthropic(api_key=settings.anthropic_api_key)


def ask(system: str, prompt: str, max_tokens: int = 900) -> tuple[str | None, dict]:
    if not settings.anthropic_api_key:
        return None, {"input_tokens": 0, "output_tokens": 0}
    msg = _client().messages.create(
        model=settings.claude_model, max_tokens=max_tokens, system=system,
        messages=[{"role": "user", "content": prompt}])
    text = "".join(b.text for b in msg.content if b.type == "text")
    return text, {"input_tokens": msg.usage.input_tokens, "output_tokens": msg.usage.output_tokens}


def ask_json(system: str, prompt: str) -> tuple[dict | None, dict]:
    text, usage = ask(system + " Respond with one JSON object only.", prompt)
    if not text:
        return None, usage
    m = re.search(r"\{.*\}", text, re.S)
    try:
        return (json.loads(m.group(0)) if m else None), usage
    except json.JSONDecodeError:
        return None, usage
