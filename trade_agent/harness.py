from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from .broker import PaperBroker
from .llm import OllamaClient
from .models import (
    Decision,
    ExecutionReport,
    FeedbackReport,
    MarketBar,
    MarketReport,
    NewsReport,
    StrategyReport,
)
from .prompts import SYSTEM_PROMPT
from .risk import RiskManager


@dataclass(frozen=True)
class HarnessCycleReport:
    timestamp: dt.datetime
    market_reports: list[MarketReport]
    news_reports: list[NewsReport]
    strategy_reports: list[StrategyReport]
    execution_reports: list[ExecutionReport]
    feedback: FeedbackReport


class MarketDataAnalysisAgent:
    def analyze(self, bars_by_symbol: dict[str, list[MarketBar]]) -> list[MarketReport]:
        reports: list[MarketReport] = []
        for symbol, bars in bars_by_symbol.items():
            if not bars:
                continue
            bars = sorted(bars, key=lambda item: item.timestamp)
            closes = [bar.close for bar in bars]
            volumes = [bar.volume for bar in bars]
            last = bars[-1]
            momentum_5d = _safe_return(closes[-6], closes[-1]) if len(closes) >= 6 else 0.0
            volatility_5d = _volatility(closes[-6:]) if len(closes) >= 6 else 0.0
            avg_volume = sum(volumes[-6:-1]) / 5 if len(volumes) >= 6 else volumes[-1]
            volume_ratio = volumes[-1] / avg_volume if avg_volume else 1.0

            score = momentum_5d * 5
            if volume_ratio > 1.3 and momentum_5d > 0:
                score += 0.15
            if volatility_5d > 0.04:
                score -= 0.20
            score = max(min(score, 1.0), -1.0)

            reports.append(
                MarketReport(
                    symbol=symbol,
                    last_price=last.close,
                    momentum_5d=momentum_5d,
                    volatility_5d=volatility_5d,
                    volume_ratio=volume_ratio,
                    score=score,
                    rationale=(
                        f"5일 수익률={momentum_5d:.2%}; "
                        f"거래량 배율={volume_ratio:.2f}; 변동성={volatility_5d:.2%}"
                    ),
                )
            )
        return sorted(reports, key=lambda item: item.score, reverse=True)


class StrategySynthesisAgent:
    def synthesize(
        self,
        market_reports: list[MarketReport],
        news_reports: dict[str, NewsReport],
    ) -> list[StrategyReport]:
        reports: list[StrategyReport] = []
        for market in market_reports:
            news = news_reports.get(
                market.symbol,
                NewsReport(market.symbol, 0.0, 0.0, [], "뉴스 근거 없음"),
            )
            combined = combined_score(market, news)
            decision = decision_from_score(combined, market.last_price)
            reports.append(
                StrategyReport(
                    symbol=market.symbol,
                    decision=decision,
                    combined_score=combined,
                    rationale=f"{market.rationale}; 뉴스={news.rationale}",
                    evidence_urls=[item.url for item in news.evidence[:3] if item.url],
                )
            )
        return sorted(reports, key=lambda item: item.combined_score, reverse=True)


class LocalLlmStrategySynthesisAgent(StrategySynthesisAgent):
    def __init__(self, llm_client: OllamaClient):
        self.llm_client = llm_client

    def synthesize(
        self,
        market_reports: list[MarketReport],
        news_reports: dict[str, NewsReport],
    ) -> list[StrategyReport]:
        reports: list[StrategyReport] = []
        for market in market_reports:
            news = news_reports.get(
                market.symbol,
                NewsReport(market.symbol, 0.0, 0.0, [], "뉴스 근거 없음"),
            )
            score = combined_score(market, news)
            prompt = build_strategy_prompt(market, news, score)
            try:
                decision = self.llm_client.decide(prompt)
            except Exception as exc:
                decision = decision_from_score(score, market.last_price)
                reason = f"로컬 LLM 호출 실패로 규칙 기반 판단을 사용했습니다: {exc}"
                decision = Decision(decision.action, decision.quantity, decision.confidence, reason)
            reports.append(
                StrategyReport(
                    symbol=market.symbol,
                    decision=decision,
                    combined_score=score,
                    rationale=decision.reason,
                    evidence_urls=[item.url for item in news.evidence[:3] if item.url],
                )
            )
        return sorted(reports, key=lambda item: item.combined_score, reverse=True)


class TradeExecutionAgent:
    def __init__(
        self,
        broker: PaperBroker,
        risk_manager: RiskManager,
        *,
        require_manual_approval: bool = True,
        approved: bool = False,
    ):
        self.broker = broker
        self.risk_manager = risk_manager
        self.require_manual_approval = require_manual_approval
        self.approved = approved

    def execute(
        self,
        *,
        report: StrategyReport,
        price: float,
        timestamp: dt.datetime,
    ) -> ExecutionReport:
        position = self.broker.position(report.symbol)
        snapshot = self.broker.snapshot({report.symbol: price})
        portfolio_notional = snapshot.equity - snapshot.cash
        risk = self.risk_manager.evaluate(
            symbol=report.symbol,
            decision=report.decision,
            price=price,
            cash=self.broker.cash,
            current_quantity=position.quantity,
            portfolio_notional=portfolio_notional,
        )
        if not risk.approved or not risk.side or risk.quantity <= 0:
            return ExecutionReport(
                symbol=report.symbol,
                decision=report.decision,
                approved=risk.approved,
                risk_reason=risk.reason,
                fill=None,
            )

        if self.require_manual_approval and not self.approved:
            return ExecutionReport(
                symbol=report.symbol,
                decision=Decision(
                    report.decision.action,
                    risk.quantity,
                    report.decision.confidence,
                    report.decision.reason,
                ),
                approved=False,
                risk_reason="수동 승인이 필요합니다",
                fill=None,
            )

        fill = self.broker.execute_market(
            symbol=report.symbol,
            side=risk.side,
            quantity=risk.quantity,
            price=price,
            timestamp=timestamp,
        )
        return ExecutionReport(
            symbol=report.symbol,
            decision=report.decision,
            approved=True,
            risk_reason=risk.reason,
            fill=fill,
        )


class FeedbackAgent:
    def summarize(
        self,
        *,
        broker: PaperBroker,
        prices: dict[str, float],
        executions: list[ExecutionReport],
    ) -> FeedbackReport:
        snapshot = broker.snapshot(prices)
        filled = [item for item in executions if item.fill]
        blocked = [item for item in executions if not item.fill and item.decision.action != "HOLD"]
        lessons = [
            f"체결={len(filled)}건, 보류 또는 차단={len(blocked)}건",
            f"현금={snapshot.cash:,.0f}원, 평가금액={snapshot.equity:,.0f}원",
        ]
        bias = "neutral"
        if blocked:
            bias = "more_conservative"
            lessons.append("차단된 주문은 주문 수량을 줄이거나 수동 검토가 필요합니다")
        return FeedbackReport(
            message="에이전트 실행 주기가 완료되었습니다",
            lessons=lessons,
            next_cycle_bias=bias,  # type: ignore[arg-type]
        )


class AgentHarness:
    def __init__(
        self,
        *,
        broker: PaperBroker,
        risk_manager: RiskManager,
        market_agent: MarketDataAnalysisAgent | None = None,
        strategy_agent: StrategySynthesisAgent | None = None,
        feedback_agent: FeedbackAgent | None = None,
        require_manual_approval: bool = True,
        approved: bool = False,
    ):
        self.broker = broker
        self.market_agent = market_agent or MarketDataAnalysisAgent()
        self.strategy_agent = strategy_agent or StrategySynthesisAgent()
        self.execution_agent = TradeExecutionAgent(
            broker,
            risk_manager,
            require_manual_approval=require_manual_approval,
            approved=approved,
        )
        self.feedback_agent = feedback_agent or FeedbackAgent()

    def run_cycle(
        self,
        *,
        bars_by_symbol: dict[str, list[MarketBar]],
        news_reports: dict[str, NewsReport],
        max_orders: int = 2,
    ) -> HarnessCycleReport:
        market_reports = self.market_agent.analyze(bars_by_symbol)
        strategy_reports = self.strategy_agent.synthesize(market_reports, news_reports)
        latest_bars = {
            symbol: sorted(bars, key=lambda item: item.timestamp)[-1]
            for symbol, bars in bars_by_symbol.items()
            if bars
        }
        prices = {symbol: bar.close for symbol, bar in latest_bars.items()}
        timestamp = max((bar.timestamp for bar in latest_bars.values()), default=dt.datetime.now())
        executions: list[ExecutionReport] = []
        for report in strategy_reports[:max_orders]:
            executions.append(
                self.execution_agent.execute(
                    report=report,
                    price=prices[report.symbol],
                    timestamp=timestamp,
                )
            )
        feedback = self.feedback_agent.summarize(
            broker=self.broker,
            prices=prices,
            executions=executions,
        )
        return HarnessCycleReport(
            timestamp=timestamp,
            market_reports=market_reports,
            news_reports=list(news_reports.values()),
            strategy_reports=strategy_reports,
            execution_reports=executions,
            feedback=feedback,
        )


def combined_score(market: MarketReport, news: NewsReport) -> float:
    return market.score * 0.7 + news.score * news.confidence * 0.3


def decision_from_score(score: float, price: float) -> Decision:
    if score >= 0.20:
        confidence = min(0.55 + score / 2, 0.9)
        return Decision("BUY", max(int(100_000 // price), 1), confidence, "종합 분석 점수가 긍정적입니다")
    if score <= -0.20:
        confidence = min(0.55 + abs(score) / 2, 0.9)
        return Decision("SELL", 999_999, confidence, "종합 분석 점수가 부정적입니다")
    return Decision("HOLD", 0, 0.65, "명확한 매매 우위가 없습니다")


def build_strategy_prompt(market: MarketReport, news: NewsReport, score: float) -> str:
    headlines = "\n".join(
        f"- {item.title} ({item.url})"
        for item in news.evidence[:5]
    )
    return f"""{SYSTEM_PROMPT}

국내주식 모의투자 행동을 결정하세요.
규칙 기반 점수를 안전 기준으로 사용하고, 근거가 명확하지 않으면 HOLD를 선택하세요.

종목코드: {market.symbol}
최근 가격: {market.last_price:.0f}
시장 분석: {market.rationale}
시장 점수: {market.score:.3f}
뉴스 점수: {news.score:.3f}
뉴스 신뢰도: {news.confidence:.3f}
종합 점수: {score:.3f}
근거:
{headlines}
"""


def _safe_return(first: float, last: float) -> float:
    if first <= 0:
        return 0.0
    return (last - first) / first


def _volatility(values: list[float]) -> float:
    returns = [_safe_return(values[index - 1], values[index]) for index in range(1, len(values))]
    if not returns:
        return 0.0
    average = sum(returns) / len(returns)
    variance = sum((value - average) ** 2 for value in returns) / len(returns)
    return variance**0.5
