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
            f"체결={len(fills)}건, 매수={len(buys)}건, 매도={len(sells)}건, "
            f"현금={snapshot.cash:,.0f}원, 평가금액={snapshot.equity:,.0f}원"
        )
        fallback_plan = "수동 승인을 유지하고 차단된 주문을 검토하며 총 투자금은 100만원 이하로 유지합니다."

        if not self.llm_client:
            return TradingBriefing(
                period=period,
                generated_at=dt.datetime.now(),
                summary=fallback_summary,
                plan=fallback_plan,
                metrics=metrics,
            )

        prompt = (
            "간결한 한국어 트레이딩 브리핑을 작성하세요. "
            "summary와 plan 키가 있는 엄격한 JSON만 반환하세요. "
            f"기간={period}; 지표={metrics}; 최근 실행 횟수={len(cycle_reports)}"
        )
        try:
            content = self.llm_client.chat_text(
                prompt=prompt,
                system_prompt="당신은 위험 관리 중심의 간결한 한국어 트레이딩 브리핑을 작성합니다.",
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
