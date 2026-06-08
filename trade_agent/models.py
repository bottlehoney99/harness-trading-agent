from __future__ import annotations

import datetime as dt
import json
import re
from dataclasses import dataclass
from typing import Literal

Action = Literal["BUY", "SELL", "HOLD"]
Side = Literal["BUY", "SELL"]


@dataclass(frozen=True)
class MarketBar:
    timestamp: dt.datetime
    symbol: str
    open: float
    high: float
    low: float
    close: float
    volume: float


@dataclass
class Position:
    symbol: str
    quantity: int = 0
    avg_price: float = 0.0

    def market_value(self, price: float) -> float:
        return self.quantity * price

    def apply_fill(self, side: Side, quantity: int, price: float) -> None:
        if quantity <= 0:
            raise ValueError("quantity must be positive")

        if side == "BUY":
            new_quantity = self.quantity + quantity
            total_cost = self.avg_price * self.quantity + price * quantity
            self.quantity = new_quantity
            self.avg_price = total_cost / new_quantity
            return

        if quantity > self.quantity:
            raise ValueError("paper broker does not allow short selling")

        self.quantity -= quantity
        if self.quantity == 0:
            self.avg_price = 0.0


@dataclass(frozen=True)
class Decision:
    action: Action
    quantity: int
    confidence: float
    reason: str

    @classmethod
    def from_json_text(cls, text: str) -> "Decision":
        payload = _extract_json_object(text)
        action = str(payload.get("action", "HOLD")).upper()
        if action not in {"BUY", "SELL", "HOLD"}:
            action = "HOLD"

        quantity = int(payload.get("quantity", 0) or 0)
        confidence = float(payload.get("confidence", 0.0) or 0.0)
        reason = str(payload.get("reason", "")).strip()

        quantity = max(quantity, 0)
        confidence = min(max(confidence, 0.0), 1.0)
        if action == "HOLD":
            quantity = 0

        return cls(
            action=action,  # type: ignore[arg-type]
            quantity=quantity,
            confidence=confidence,
            reason=reason[:300],
        )


@dataclass(frozen=True)
class Fill:
    timestamp: dt.datetime
    symbol: str
    side: Side
    quantity: int
    price: float
    notional: float


@dataclass(frozen=True)
class NewsItem:
    source: str
    title: str
    url: str
    published_at: dt.datetime | None
    summary: str = ""


@dataclass(frozen=True)
class NewsReport:
    symbol: str
    score: float
    confidence: float
    evidence: list[NewsItem]
    rationale: str


@dataclass(frozen=True)
class MarketReport:
    symbol: str
    last_price: float
    momentum_5d: float
    volatility_5d: float
    volume_ratio: float
    score: float
    rationale: str


@dataclass(frozen=True)
class StrategyReport:
    symbol: str
    decision: Decision
    combined_score: float
    rationale: str
    evidence_urls: list[str]


@dataclass(frozen=True)
class ExecutionReport:
    symbol: str
    decision: Decision
    approved: bool
    risk_reason: str
    fill: Fill | None


@dataclass(frozen=True)
class FeedbackReport:
    message: str
    lessons: list[str]
    next_cycle_bias: Literal["more_conservative", "neutral", "more_aggressive"]


def _extract_json_object(text: str) -> dict:
    text = text.strip()
    try:
        value = json.loads(text)
        if isinstance(value, dict):
            return value
    except json.JSONDecodeError:
        pass

    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise ValueError(f"LLM response did not contain JSON: {text[:200]}")

    value = json.loads(match.group(0))
    if not isinstance(value, dict):
        raise ValueError("LLM JSON response must be an object")
    return value
