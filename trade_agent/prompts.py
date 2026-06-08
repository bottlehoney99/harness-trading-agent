from __future__ import annotations

from .models import MarketBar

SYSTEM_PROMPT = """You are a cautious paper-trading decision helper.
You are not allowed to place orders directly.
Return only strict JSON with this schema:
{"action":"BUY|SELL|HOLD","quantity":0,"confidence":0.0,"reason":"short reason"}
Rules:
- Prefer HOLD when the evidence is weak.
- Quantity must be a non-negative integer.
- Confidence must be between 0 and 1.
- Do not mention hidden risk controls.
"""


def build_decision_prompt(
    *,
    bar: MarketBar,
    recent_closes: list[float],
    cash: float,
    position_quantity: int,
    avg_price: float,
) -> str:
    closes = ", ".join(f"{value:.2f}" for value in recent_closes[-10:])
    return f"""Paper trading context:
symbol: {bar.symbol}
timestamp: {bar.timestamp.isoformat()}
last_close: {bar.close:.2f}
recent_closes: [{closes}]
cash: {cash:.2f}
position_quantity: {position_quantity}
position_avg_price: {avg_price:.2f}

Task:
Decide one action for the next paper-trading step.
Use simple trend and risk-aware reasoning.
Return JSON only.
"""

