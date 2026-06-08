import datetime as dt
import unittest

from trade_agent.broker import PaperBroker
from trade_agent.harness import AgentHarness
from trade_agent.models import MarketBar, NewsItem, NewsReport
from trade_agent.news import score_news
from trade_agent.risk import RiskConfig, RiskManager


class HarnessTest(unittest.TestCase):
    def test_runs_multi_agent_cycle_and_respects_capital(self):
        bars = [
            MarketBar(dt.datetime(2026, 5, 20), "005930", 70_000, 71_000, 69_000, 70_000, 1_000),
            MarketBar(dt.datetime(2026, 5, 21), "005930", 71_000, 72_000, 70_000, 71_000, 1_100),
            MarketBar(dt.datetime(2026, 5, 22), "005930", 72_000, 73_000, 71_000, 72_000, 1_200),
            MarketBar(dt.datetime(2026, 5, 25), "005930", 73_000, 74_000, 72_000, 73_000, 1_300),
            MarketBar(dt.datetime(2026, 5, 26), "005930", 74_000, 75_000, 73_000, 74_000, 1_400),
            MarketBar(dt.datetime(2026, 5, 27), "005930", 75_000, 77_000, 74_000, 76_000, 2_000),
        ]
        news = score_news(
            "005930",
            [
                NewsItem(
                    source="sample",
                    title="삼성전자 호실적과 수주 증가",
                    url="https://example.com",
                    published_at=None,
                )
            ],
        )
        broker = PaperBroker(cash=1_000_000)
        risk = RiskManager(
            RiskConfig(
                allowed_symbols={"005930"},
                max_trade_notional=200_000,
                max_position_notional=350_000,
                max_total_notional=1_000_000,
                max_quantity_per_order=100,
            )
        )
        harness = AgentHarness(broker=broker, risk_manager=risk)

        report = harness.run_cycle(
            bars_by_symbol={"005930": bars},
            news_reports={"005930": news},
        )

        self.assertEqual(len(report.market_reports), 1)
        self.assertEqual(len(report.strategy_reports), 1)
        self.assertLessEqual(sum(fill.notional for fill in broker.fills), 1_000_000)
        self.assertEqual(len(broker.fills), 0)

    def test_manual_approval_allows_paper_fill(self):
        bars = [
            MarketBar(dt.datetime(2026, 5, 20), "005930", 70_000, 71_000, 69_000, 70_000, 1_000),
            MarketBar(dt.datetime(2026, 5, 21), "005930", 71_000, 72_000, 70_000, 71_000, 1_100),
            MarketBar(dt.datetime(2026, 5, 22), "005930", 72_000, 73_000, 71_000, 72_000, 1_200),
            MarketBar(dt.datetime(2026, 5, 25), "005930", 73_000, 74_000, 72_000, 73_000, 1_300),
            MarketBar(dt.datetime(2026, 5, 26), "005930", 74_000, 75_000, 73_000, 74_000, 1_400),
            MarketBar(dt.datetime(2026, 5, 27), "005930", 75_000, 77_000, 74_000, 76_000, 2_000),
        ]
        broker = PaperBroker(cash=1_000_000)
        risk = RiskManager(
            RiskConfig(
                allowed_symbols={"005930"},
                max_trade_notional=300_000,
                max_position_notional=350_000,
                max_total_notional=1_000_000,
                max_quantity_per_order=100,
            )
        )
        harness = AgentHarness(
            broker=broker,
            risk_manager=risk,
            require_manual_approval=True,
            approved=True,
        )
        news = score_news(
            "005930",
            [NewsItem("sample", "호실적 수주 증가", "https://example.com", None)],
        )

        harness.run_cycle(bars_by_symbol={"005930": bars}, news_reports={"005930": news})

        self.assertEqual(len(broker.fills), 1)


class NewsScoringTest(unittest.TestCase):
    def test_scores_positive_and_negative_keywords(self):
        report = score_news(
            "000660",
            [
                NewsItem("sample", "수주 증가와 성장 기대", "https://example.com/a", None),
                NewsItem("sample", "규제 우려", "https://example.com/b", None),
            ],
        )
        self.assertIsInstance(report, NewsReport)
        self.assertGreater(report.confidence, 0)


if __name__ == "__main__":
    unittest.main()
