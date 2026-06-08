from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path

from .agent import TradingAgent
from .broker import PaperBroker
from .data import load_bars_by_symbol, load_bars_csv, load_news_reports_json
from .harness import AgentHarness, LocalLlmStrategySynthesisAgent
from .llm import MockLlmClient, OllamaClient
from .localization import action_label, period_label, universe_label
from .news import DartDisclosureSource, NaverNewsSource, NewsCollectorAgent
from .reporting import TradeResultBriefingAgent
from .risk import RiskConfig, RiskManager
from .schedule import VolatilityScheduleAgent
from .serialization import to_jsonable
from .service import AlwaysOnTradingService, ServiceConfig
from .universe import candidate_names, load_candidate_universe


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="trade-agent",
        description="국내주식 로컬 LLM 트레이딩 에이전트",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="단일 종목 모의투자 실행")
    run_parser.add_argument("--data", default="data/sample_prices.csv")
    run_parser.add_argument("--symbol", required=True)
    run_parser.add_argument("--initial-cash", type=float, default=10_000.0)
    run_parser.add_argument("--mock-llm", action="store_true")
    run_parser.add_argument("--model", default="llama3.1:8b")
    run_parser.add_argument("--ollama-url", default="http://localhost:11434/api/chat")
    run_parser.add_argument("--max-trade-notional", type=float, default=1_000.0)
    run_parser.add_argument("--max-position-notional", type=float, default=3_000.0)
    run_parser.add_argument("--min-confidence", type=float, default=0.55)

    harness_parser = subparsers.add_parser("harness-run", help="멀티 에이전트 모의투자 실행")
    harness_parser.add_argument("--data", default="data/sample_kr_prices.csv")
    harness_parser.add_argument("--news", default="data/sample_news.json")
    harness_parser.add_argument("--universe-file", default="data/universe_kr_sample.csv")
    harness_parser.add_argument("--universe", nargs="+", default=["kospi200", "kosdaq150"])
    harness_parser.add_argument("--symbols", nargs="+", default=None)
    harness_parser.add_argument("--initial-cash", type=float, default=1_000_000.0)
    harness_parser.add_argument("--capital-limit", type=float, default=1_000_000.0)
    harness_parser.add_argument("--max-trade-notional", type=float, default=300_000.0)
    harness_parser.add_argument("--max-position-notional", type=float, default=350_000.0)
    harness_parser.add_argument("--max-orders", type=int, default=2)
    harness_parser.add_argument("--approve-paper-orders", action="store_true")
    harness_parser.add_argument("--use-local-llm", action="store_true")
    harness_parser.add_argument("--model", default="llama3.1:8b")
    harness_parser.add_argument("--ollama-url", default="http://localhost:11434/api/chat")
    harness_parser.add_argument("--live-news", action="store_true")
    harness_parser.add_argument("--briefing-period", choices=["daily", "weekly", "monthly", "all"], default="daily")
    harness_parser.add_argument("--output-json", default=None)

    service_parser = subparsers.add_parser("service-run", help="24시간 상주 에이전트 실행")
    service_parser.add_argument("--repo-root", default=".")
    service_parser.add_argument("--state-file", default="artifacts/service_state.json")
    service_parser.add_argument("--heartbeat-file", default="artifacts/agent_heartbeat.json")
    service_parser.add_argument("--log-file", default="artifacts/agent_service.log")
    service_parser.add_argument("--output-dir", default="artifacts/service_runs")
    service_parser.add_argument("--poll-seconds", type=int, default=30)
    service_parser.add_argument("--grace-minutes", type=int, default=20)
    service_parser.add_argument("--run-now", action="store_true")
    service_parser.add_argument("--once", action="store_true")
    service_parser.add_argument("--without-local-llm", action="store_true")
    service_parser.add_argument("--live-news", action="store_true")
    service_parser.add_argument("--model", default="llama3.1:8b")
    service_parser.add_argument("--ollama-url", default="http://localhost:11434/api/chat")
    service_parser.add_argument("--data", default="data/sample_kr_prices.csv")
    service_parser.add_argument("--news", default="data/sample_news.json")
    service_parser.add_argument("--universe-file", default="data/universe_kr_sample.csv")

    args = parser.parse_args(argv)
    if args.command == "run":
        return _run(args)
    if args.command == "harness-run":
        return _harness_run(args)
    if args.command == "service-run":
        return _service_run(args)
    return 1


def _run(args: argparse.Namespace) -> int:
    bars = load_bars_csv(args.data, args.symbol)
    if not bars:
        print(f"{args.symbol} 종목의 가격 데이터를 찾지 못했습니다")
        return 2

    broker = PaperBroker(cash=args.initial_cash)
    risk = RiskManager(
        RiskConfig(
            allowed_symbols={args.symbol.upper()},
            max_trade_notional=args.max_trade_notional,
            max_position_notional=args.max_position_notional,
            min_confidence=args.min_confidence,
        )
    )

    agent = TradingAgent(
        broker=broker,
        risk_manager=risk,
        mock_llm_client=MockLlmClient() if args.mock_llm else None,
        llm_client=None if args.mock_llm else OllamaClient(model=args.model, url=args.ollama_url),
    )

    events = agent.run(bars)
    for event in events:
        fill_text = "-"
        if event.fill:
            fill_text = (
                f"{action_label(event.fill.side)} {event.fill.quantity}주 "
                f"@ {event.fill.price:.2f}"
            )
        print(
            f"{event.bar.timestamp.date()} "
            f"{event.bar.symbol} 종가={event.bar.close:.2f} "
            f"판단={action_label(event.decision.action)}/{event.decision.quantity}주 "
            f"신뢰도={event.decision.confidence:.2f} "
            f"리스크={event.risk_reason} 체결={fill_text} "
            f"현금={event.cash:.2f} 평가금액={event.equity:.2f}"
        )

    final_position = broker.position(args.symbol.upper())
    print("")
    print("최종 요약")
    print(f"현금: {broker.cash:.2f}")
    print(f"보유 수량: {final_position.quantity}주 / 평균 매입가 {final_position.avg_price:.2f}")
    print(f"체결 건수: {len(broker.fills)}")
    return 0


def _harness_run(args: argparse.Namespace) -> int:
    candidates = load_candidate_universe(args.universe_file, set(args.universe))
    names = candidate_names(candidates)
    if args.symbols:
        symbols = [symbol.upper().zfill(6) for symbol in args.symbols]
    else:
        symbols = [item.symbol for item in candidates]

    bars_by_symbol = load_bars_by_symbol(args.data, symbols)
    if not bars_by_symbol:
        print("선정된 후보 종목의 가격 데이터를 찾지 못했습니다")
        return 2

    if args.live_news:
        today = dt.date.today()
        start_date = (today - dt.timedelta(days=7)).strftime("%Y%m%d")
        end_date = today.strftime("%Y%m%d")
        collector = NewsCollectorAgent(
            naver=NaverNewsSource.from_env(),
            dart=DartDisclosureSource.from_env(),
        )
        news_reports = collector.collect(
            list(bars_by_symbol.keys()),
            names,
            start_date=start_date,
            end_date=end_date,
        )
    else:
        all_news_reports = load_news_reports_json(args.news)
        news_reports = {
            symbol: all_news_reports[symbol]
            for symbol in bars_by_symbol.keys()
            if symbol in all_news_reports
        }

    broker = PaperBroker(cash=args.initial_cash)
    risk = RiskManager(
        RiskConfig(
            allowed_symbols=set(symbols),
            max_trade_notional=args.max_trade_notional,
            max_position_notional=args.max_position_notional,
            max_total_notional=args.capital_limit,
            max_quantity_per_order=100,
            min_confidence=0.55,
        )
    )
    llm_client = OllamaClient(model=args.model, url=args.ollama_url) if args.use_local_llm else None
    strategy_agent = LocalLlmStrategySynthesisAgent(llm_client) if llm_client else None
    harness = AgentHarness(
        broker=broker,
        risk_manager=risk,
        strategy_agent=strategy_agent,
        require_manual_approval=True,
        approved=args.approve_paper_orders,
    )
    report = harness.run_cycle(
        bars_by_symbol=bars_by_symbol,
        news_reports=news_reports,
        max_orders=args.max_orders,
    )
    latest_prices = {
        symbol: sorted(bars, key=lambda item: item.timestamp)[-1].close
        for symbol, bars in bars_by_symbol.items()
        if bars
    }
    briefing_agent = TradeResultBriefingAgent(llm_client=llm_client)
    periods = ["daily", "weekly", "monthly"] if args.briefing_period == "all" else [args.briefing_period]
    briefings = [
        briefing_agent.create_briefing(
            period=period,
            broker=broker,
            cycle_reports=[report],
            latest_prices=latest_prices,
        )
        for period in periods
    ]

    universe_text = ", ".join(universe_label(item) for item in args.universe)
    print(f"에이전트 실행 시각: {report.timestamp.isoformat()}")
    print(f"후보군: {universe_text} (전체 {len(symbols)}개, 가격 데이터 확인 {len(bars_by_symbol)}개)")
    print("수동 승인:", "승인됨" if args.approve_paper_orders else "승인 대기")
    print("")
    print("[변동성 중심 점검 시간]")
    for window in VolatilityScheduleAgent().default_windows():
        print(f"{window.label} {window.time.strftime('%H:%M')} - {window.reason}")
    print("")
    print("[시장 데이터 분석]")
    for item in report.market_reports:
        print(
            f"{item.symbol} 가격={item.last_price:,.0f}원 "
            f"점수={item.score:.2f} {item.rationale}"
        )
    print("")
    print("[전략 종합 판단]")
    for item in report.strategy_reports:
        print(
            f"{item.symbol} 판단={action_label(item.decision.action)}/{item.decision.quantity}주 "
            f"신뢰도={item.decision.confidence:.2f} "
            f"종합점수={item.combined_score:.2f}"
        )
    print("")
    print("[주문 실행 결과]")
    for item in report.execution_reports:
        fill_text = "-"
        if item.fill:
            fill_text = f"{action_label(item.fill.side)} {item.fill.quantity}주 @ {item.fill.price:,.0f}원"
        approval_text = "승인" if item.approved else "미승인"
        print(f"{item.symbol} 승인상태={approval_text} 리스크={item.risk_reason} 체결={fill_text}")
    print("")
    print("[피드백]")
    print(report.feedback.message)
    for lesson in report.feedback.lessons:
        print(f"- {lesson}")
    print("")
    print("[결과 브리핑]")
    for briefing in briefings:
        print(period_label(briefing.period))
        print(briefing.summary)
        print(f"향후 계획: {briefing.plan}")

    if args.output_json:
        output_path = Path(args.output_json)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "timestamp": report.timestamp,
            "manual_approval": "approved" if args.approve_paper_orders else "required",
            "manual_approval_label": "승인됨" if args.approve_paper_orders else "승인 대기",
            "universe": args.universe,
            "symbols_requested": symbols,
            "symbols_with_price_data": list(bars_by_symbol.keys()),
            "latest_prices": latest_prices,
            "risk_limits": {
                "capital_limit": args.capital_limit,
                "max_trade_notional": args.max_trade_notional,
                "max_position_notional": args.max_position_notional,
                "max_orders": args.max_orders,
            },
            "market_reports": report.market_reports,
            "news_reports": report.news_reports,
            "strategy_reports": report.strategy_reports,
            "execution_reports": report.execution_reports,
            "feedback": report.feedback,
            "briefings": briefings,
            "paper_cash": broker.cash,
            "paper_fills": broker.fills,
        }
        output_path.write_text(
            json.dumps(to_jsonable(payload), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print("")
        print(f"JSON 결과 파일: {output_path}")
    return 0


def _service_run(args: argparse.Namespace) -> int:
    repo_root = Path(args.repo_root).resolve()

    def resolve_path(value: str) -> Path:
        path = Path(value)
        return path if path.is_absolute() else repo_root / path

    service = AlwaysOnTradingService(
        ServiceConfig(
            repo_root=repo_root,
            state_file=resolve_path(args.state_file),
            heartbeat_file=resolve_path(args.heartbeat_file),
            log_file=resolve_path(args.log_file),
            output_dir=resolve_path(args.output_dir),
            poll_seconds=args.poll_seconds,
            grace_minutes=args.grace_minutes,
            use_local_llm=not args.without_local_llm,
            live_news=args.live_news,
            model=args.model,
            ollama_url=args.ollama_url,
            data=args.data,
            news=args.news,
            universe_file=args.universe_file,
        )
    )
    print("24시간 상주 에이전트를 시작합니다")
    print(f"상태 파일: {service.config.heartbeat_file}")
    print(f"로그 파일: {service.config.log_file}")
    print(f"중지 방법: {service.stop_file} 파일 생성")
    if args.once:
        return service.run_once()
    service.run_forever(run_now=args.run_now)
    return 0
