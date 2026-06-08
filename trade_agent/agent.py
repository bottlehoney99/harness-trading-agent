from __future__ import annotations

from dataclasses import dataclass

from .broker import PaperBroker
from .llm import MockLlmClient, OllamaClient
from .models import Decision, Fill, MarketBar
from .prompts import build_decision_prompt
from .risk import RiskManager


@dataclass(frozen=True)
class AgentEvent:
    bar: MarketBar
    decision: Decision
    risk_reason: str
    fill: Fill | None
    equity: float
    cash: float


class TradingAgent:
    def __init__(
        self,
        *,
        broker: PaperBroker,
        risk_manager: RiskManager,
        llm_client: OllamaClient | None = None,
        mock_llm_client: MockLlmClient | None = None,
    ):
        if not llm_client and not mock_llm_client:
            raise ValueError("one LLM client must be provided")
        self.broker = broker
        self.risk_manager = risk_manager
        self.llm_client = llm_client
        self.mock_llm_client = mock_llm_client

    def run(self, bars: list[MarketBar]) -> list[AgentEvent]:
        events: list[AgentEvent] = []
        recent_closes: list[float] = []
        latest_prices: dict[str, float] = {}

        for bar in bars:
            latest_prices[bar.symbol] = bar.close
            position = self.broker.position(bar.symbol)
            recent_closes.append(bar.close)

            decision = self._decide(
                bar=bar,
                recent_closes=recent_closes,
                position_quantity=position.quantity,
                avg_price=position.avg_price,
            )
            risk = self.risk_manager.evaluate(
                symbol=bar.symbol,
                decision=decision,
                price=bar.close,
                cash=self.broker.cash,
                current_quantity=position.quantity,
            )

            fill = None
            if risk.approved and risk.side and risk.quantity > 0:
                fill = self.broker.execute_market(
                    symbol=bar.symbol,
                    side=risk.side,
                    quantity=risk.quantity,
                    price=bar.close,
                    timestamp=bar.timestamp,
                )

            snapshot = self.broker.snapshot(latest_prices)
            events.append(
                AgentEvent(
                    bar=bar,
                    decision=decision,
                    risk_reason=risk.reason,
                    fill=fill,
                    equity=snapshot.equity,
                    cash=snapshot.cash,
                )
            )

        return events

    def _decide(
        self,
        *,
        bar: MarketBar,
        recent_closes: list[float],
        position_quantity: int,
        avg_price: float,
    ) -> Decision:
        if self.mock_llm_client:
            return self.mock_llm_client.decide_from_market(
                bar=bar,
                recent_closes=recent_closes,
                position_quantity=position_quantity,
            )

        assert self.llm_client is not None
        prompt = build_decision_prompt(
            bar=bar,
            recent_closes=recent_closes,
            cash=self.broker.cash,
            position_quantity=position_quantity,
            avg_price=avg_price,
        )
        return self.llm_client.decide(prompt)

