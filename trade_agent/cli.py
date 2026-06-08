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
from .news import DartDisclosureSource, NaverNewsSource, NewsCollectorAgent
from .reporting import TradeResultBriefingAgent
from .risk import RiskConfig, RiskManager
from .schedule import VolatilityScheduleAgent
from .serialization import to_jsonable
from .universe import candidate_names, load_candidate_universe


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="trade-agent")
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="run paper trading")
    run_parser.add_argument("--data", default="data/sample_prices.csv")
    run_parser.add_argument("--symbol", required=True)
    run_parser.add_argument("--initial-cash", type=float, default=10_000.0)
    run_parser.add_argument("--mock-llm", action="store_true")
    run_parser.add_argument("--model", default="llama3.1:8b")
    run_parser.add_argument("--ollama-url", default="http://localhost:11434/api/chat")
    run_parser.add_argument("--max-trade-notional", type=float, default=1_000.0)
    run_parser.add_argument("--max-position-notional", type=float, default=3_000.0)
    run_parser.add_argument("--min-confidence", type=float, default=0.55)

    harness_parser = subparsers.add_parser("harness-run", help="run multi-agent paper trading harness")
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

    args = parser.parse_args(argv)
    if args.command == "run":
        return _run(args)
    if args.command == "harness-run":
        return _harness_run(args)
    return 1


def _run(args: argparse.Namespace) -> int:
    bars = load_bars_csv(args.data, args.symbol)
    if not bars:
        print(f"No bars found for symbol {args.symbol}")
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
                f"{event.fill.side} {event.fill.quantity} "
                f"@ {event.fill.price:.2f}"
            )
        print(
            f"{event.bar.timestamp.date()} "
            f"{event.bar.symbol} close={event.bar.close:.2f} "
            f"decision={event.decision.action}/{event.decision.quantity} "
            f"confidence={event.decision.confidence:.2f} "
            f"risk={event.risk_reason} fill={fill_text} "
            f"cash={event.cash:.2f} equity={event.equity:.2f}"
        )

    final_position = broker.position(args.symbol.upper())
    print("")
    print("Final summary")
    print(f"cash: {broker.cash:.2f}")
    print(f"position: {final_position.quantity} shares @ avg {final_position.avg_price:.2f}")
    print(f"fills: {len(broker.fills)}")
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
        print("No bars found for harness symbols")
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

    print(f"Harness cycle: {report.timestamp.isoformat()}")
    print(f"Universe: {', '.join(args.universe)} ({len(symbols)} candidates, {len(bars_by_symbol)} with price data)")
    print("Manual approval:", "approved" if args.approve_paper_orders else "required")
    print("")
    print("[Volatility windows]")
    for window in VolatilityScheduleAgent().default_windows():
        print(f"{window.label} {window.time.strftime('%H:%M')} - {window.reason}")
    print("")
    print("[Market analysis]")
    for item in report.market_reports:
        print(
            f"{item.symbol} price={item.last_price:,.0f} "
            f"score={item.score:.2f} {item.rationale}"
        )
    print("")
    print("[Strategy synthesis]")
    for item in report.strategy_reports:
        print(
            f"{item.symbol} decision={item.decision.action}/{item.decision.quantity} "
            f"confidence={item.decision.confidence:.2f} "
            f"combined={item.combined_score:.2f}"
        )
    print("")
    print("[Execution]")
    for item in report.execution_reports:
        fill_text = "-"
        if item.fill:
            fill_text = f"{item.fill.side} {item.fill.quantity} @ {item.fill.price:,.0f}"
        print(f"{item.symbol} approved={item.approved} risk={item.risk_reason} fill={fill_text}")
    print("")
    print("[Feedback]")
    print(report.feedback.message)
    for lesson in report.feedback.lessons:
        print(f"- {lesson}")
    print("")
    print("[Briefing]")
    for briefing in briefings:
        print(f"{briefing.period}")
        print(briefing.summary)
        print(f"plan: {briefing.plan}")

    if args.output_json:
        output_path = Path(args.output_json)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "timestamp": report.timestamp,
            "manual_approval": "approved" if args.approve_paper_orders else "required",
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
        print(f"JSON output: {output_path}")
    return 0
