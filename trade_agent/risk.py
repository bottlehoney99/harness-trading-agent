from __future__ import annotations

from dataclasses import dataclass, field

from .models import Decision, Side


@dataclass(frozen=True)
class RiskConfig:
    allowed_symbols: set[str] = field(default_factory=set)
    max_trade_notional: float = 1_000.0
    max_position_notional: float = 3_000.0
    max_total_notional: float | None = None
    max_quantity_per_order: int = 20
    min_confidence: float = 0.55
    allow_short: bool = False


@dataclass(frozen=True)
class RiskResult:
    approved: bool
    side: Side | None
    quantity: int
    reason: str


class RiskManager:
    def __init__(self, config: RiskConfig):
        self.config = config

    def evaluate(
        self,
        *,
        symbol: str,
        decision: Decision,
        price: float,
        cash: float,
        current_quantity: int,
        portfolio_notional: float = 0.0,
    ) -> RiskResult:
        if self.config.allowed_symbols and symbol not in self.config.allowed_symbols:
            return RiskResult(False, None, 0, f"{symbol} is not allowed")

        if decision.action == "HOLD":
            return RiskResult(True, None, 0, "hold")

        if decision.confidence < self.config.min_confidence:
            return RiskResult(False, None, 0, "confidence below threshold")

        if decision.quantity <= 0:
            return RiskResult(False, None, 0, "quantity must be positive")

        quantity = min(decision.quantity, self.config.max_quantity_per_order)
        notional = quantity * price
        if notional > self.config.max_trade_notional:
            quantity = int(self.config.max_trade_notional // price)
            notional = quantity * price

        if quantity <= 0:
            return RiskResult(False, None, 0, "order is below minimum affordable size")

        if decision.action == "BUY":
            if notional > cash:
                quantity = int(cash // price)
                notional = quantity * price
            if quantity <= 0:
                return RiskResult(False, None, 0, "insufficient cash")

            if self.config.max_total_notional is not None:
                total_remaining = self.config.max_total_notional - portfolio_notional
                if total_remaining <= 0:
                    return RiskResult(False, None, 0, "total exposure limit reached")
                if notional > total_remaining:
                    quantity = int(total_remaining // price)
                    notional = quantity * price
                if quantity <= 0:
                    return RiskResult(False, None, 0, "total exposure limit reached")

            next_position_notional = (current_quantity + quantity) * price
            if next_position_notional > self.config.max_position_notional:
                allowed_quantity = int(self.config.max_position_notional // price) - current_quantity
                quantity = max(allowed_quantity, 0)
            if quantity <= 0:
                return RiskResult(False, None, 0, "position limit reached")

            return RiskResult(True, "BUY", quantity, "approved")

        if not self.config.allow_short and quantity > current_quantity:
            quantity = current_quantity
        if quantity <= 0:
            return RiskResult(False, None, 0, "nothing to sell")

        return RiskResult(True, "SELL", quantity, "approved")
