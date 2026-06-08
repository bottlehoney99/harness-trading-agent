from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass

from .broker import PaperBroker
from .harness import HarnessCycleReport
from .llm import OllamaClient


@dataclass(frozen=True)
class TradingBriefing:
    period: str
    generated_at: dt.datetime
    summary: str
    plan: str
    metrics: dict[str, float]


class TradeResultBriefingAgent:
    def __init__(self, llm_client: OllamaClient | None = None):
        self.llm_client = llm_client

    def create_briefing(
        self,
        *,
        period: str,
        broker: PaperBroker,
        cycle_reports: list[HarnessCycleReport],
        latest_prices: dict[str, float],
    ) -> TradingBriefing:
        snapshot = broker.snapshot(latest_prices)
        fills = [fill for report in cycle_reports for execution in report.execution_reports if execution.fill for fill in [execution.fill]]
        buys = [fill for fill in fills if fill.side == "BUY"]
        sells = [fill for fill in fills if fill.side == "SELL"]
        metrics = {
            "cash": snapshot.cash,
            "equity": snapshot.equity,
            "fills": float(len(fills)),
            "buys": float(len(buys)),
            "sells": float(len(sells)),
        }
        fallback_summary = (
            f"fills={len(fills)}, buys={len(buys)}, sells={len(sells)}, "
            f"cash={snapshot.cash:,.0f}, equity={snapshot.equity:,.0f}"
        )
        fallback_plan = "Keep manual approval on, review rejected orders, and keep exposure below the 1,000,000 KRW cap."

        if not self.llm_client:
            return TradingBriefing(
                period=period,
                generated_at=dt.datetime.now(),
                summary=fallback_summary,
                plan=fallback_plan,
                metrics=metrics,
            )

        prompt = (
            "Create a concise Korean trading briefing. "
            "Return strict JSON only with keys summary and plan. "
            f"Period={period}; metrics={metrics}; recent_cycles={len(cycle_reports)}"
        )
        try:
            content = self.llm_client.chat_text(
                prompt=prompt,
                system_prompt="You write concise risk-aware Korean trading briefings.",
                temperature=0.2,
            )
            payload = json.loads(content)
            summary = str(payload.get("summary") or fallback_summary)
            plan = str(payload.get("plan") or fallback_plan)
        except Exception:
            summary = fallback_summary
            plan = fallback_plan

        return TradingBriefing(
            period=period,
            generated_at=dt.datetime.now(),
            summary=summary,
            plan=plan,
            metrics=metrics,
        )
