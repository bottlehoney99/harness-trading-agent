import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path

from trade_agent.broker import PaperBroker
from trade_agent.news import parse_dart_disclosures, parse_naver_news
from trade_agent.reporting import TradeResultBriefingAgent
from trade_agent.universe import load_candidate_universe


class SourceParserTest(unittest.TestCase):
    def test_parse_naver_news_json(self):
        items = parse_naver_news(
            {
                "items": [
                    {
                        "title": "삼성전자 <b>호실적</b>",
                        "description": "수주 증가",
                        "originallink": "https://example.com/a",
                        "pubDate": "Mon, 08 Jun 2026 09:00:00 +0900",
                    }
                ]
            },
            limit=5,
        )
        self.assertEqual(items[0].title, "삼성전자 호실적")
        self.assertEqual(items[0].published_at.year, 2026)

    def test_parse_dart_disclosures_filters_symbol(self):
        items = parse_dart_disclosures(
            {
                "list": [
                    {
                        "stock_code": "005930",
                        "corp_name": "삼성전자",
                        "report_nm": "주요사항보고서",
                        "rcept_no": "20260608000001",
                        "rcept_dt": "20260608",
                    },
                    {
                        "stock_code": "000660",
                        "corp_name": "SK하이닉스",
                        "report_nm": "주요사항보고서",
                        "rcept_no": "20260608000002",
                        "rcept_dt": "20260608",
                    },
                ]
            },
            symbol="005930",
            limit=5,
        )
        self.assertEqual(len(items), 1)
        self.assertIn("rcpNo=20260608000001", items[0].url)


class UniverseTest(unittest.TestCase):
    def test_load_candidate_universe_filters_indexes(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "universe.csv"
            path.write_text(
                "symbol,name,universe,market\n"
                "005930,Samsung,kospi200,KOSPI\n"
                "091990,Caregen,kosdaq150,KOSDAQ\n",
                encoding="utf-8",
            )
            rows = load_candidate_universe(path, {"kosdaq150"})
        self.assertEqual([row.symbol for row in rows], ["091990"])


class ReportingTest(unittest.TestCase):
    def test_briefing_fallback_without_llm(self):
        broker = PaperBroker(cash=1_000_000)
        briefing = TradeResultBriefingAgent().create_briefing(
            period="monthly",
            broker=broker,
            cycle_reports=[],
            latest_prices={},
        )
        self.assertEqual(briefing.period, "monthly")
        self.assertIn("fills=0", briefing.summary)


if __name__ == "__main__":
    unittest.main()

