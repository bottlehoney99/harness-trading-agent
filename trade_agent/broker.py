from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

from .models import Fill, Position, Side


@dataclass
class AccountSnapshot:
    cash: float
    equity: float
    positions: dict[str, Position]


@dataclass
class PaperBroker:
    cash: float = 10_000.0
    positions: dict[str, Position] = field(default_factory=dict)
    fills: list[Fill] = field(default_factory=list)

    def position(self, symbol: str) -> Position:
        if symbol not in self.positions:
            self.positions[symbol] = Position(symbol=symbol)
        return self.positions[symbol]

    def execute_market(
        self,
        *,
        symbol: str,
        side: Side,
        quantity: int,
        price: float,
        timestamp: dt.datetime,
    ) -> Fill:
        if quantity <= 0:
            raise ValueError("quantity must be positive")
        if price <= 0:
            raise ValueError("price must be positive")

        notional = quantity * price
        position = self.position(symbol)

        if side == "BUY":
            if notional > self.cash:
                raise ValueError("insufficient paper cash")
            self.cash -= notional
            position.apply_fill(side, quantity, price)
        else:
            position.apply_fill(side, quantity, price)
            self.cash += notional

        fill = Fill(
            timestamp=timestamp,
            symbol=symbol,
            side=side,
            quantity=quantity,
            price=price,
            notional=notional,
        )
        self.fills.append(fill)
        return fill

    def snapshot(self, prices: dict[str, float]) -> AccountSnapshot:
        equity = self.cash
        copied_positions: dict[str, Position] = {}
        for symbol, position in self.positions.items():
            copied_positions[symbol] = Position(
                symbol=position.symbol,
                quantity=position.quantity,
                avg_price=position.avg_price,
            )
            equity += position.market_value(prices.get(symbol, position.avg_price))
        return AccountSnapshot(cash=self.cash, equity=equity, positions=copied_positions)

