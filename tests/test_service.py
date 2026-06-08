import datetime as dt
import tempfile
import unittest
from pathlib import Path

from trade_agent.service import (
    AlwaysOnSchedule,
    AlwaysOnTradingService,
    ServiceConfig,
    _is_last_business_day,
)


class AlwaysOnScheduleTest(unittest.TestCase):
    def test_weekday_has_three_trading_jobs_and_daily_briefing(self):
        jobs = AlwaysOnSchedule().jobs_for_date(dt.date(2026, 6, 8))
        keys = [job.key for job in jobs]
        self.assertIn("장초반_분석", keys)
        self.assertIn("오전_재분석", keys)
        self.assertIn("마감전_위험점검", keys)
        self.assertIn("일일_브리핑", keys)

    def test_friday_has_weekly_briefing(self):
        jobs = AlwaysOnSchedule().jobs_for_date(dt.date(2026, 6, 12))
        self.assertIn("주간_브리핑", [job.key for job in jobs])

    def test_weekend_has_research_job_only(self):
        jobs = AlwaysOnSchedule().jobs_for_date(dt.date(2026, 6, 13))
        self.assertEqual([job.key for job in jobs], ["주말_자료점검"])

    def test_last_business_day(self):
        self.assertTrue(_is_last_business_day(dt.date(2026, 6, 30)))
        self.assertFalse(_is_last_business_day(dt.date(2026, 6, 29)))


class AlwaysOnServiceTest(unittest.TestCase):
    def test_due_jobs_respects_grace_window(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            service = AlwaysOnTradingService(
                ServiceConfig(
                    repo_root=root,
                    state_file=root / "state.json",
                    heartbeat_file=root / "heartbeat.json",
                    log_file=root / "service.log",
                    output_dir=root / "runs",
                    use_local_llm=False,
                )
            )
            due = service.due_jobs(dt.datetime(2026, 6, 8, 9, 25))
            self.assertEqual([job.key for job in due], ["장초반_분석"])
            expired = service.due_jobs(dt.datetime(2026, 6, 8, 9, 50))
            self.assertEqual(expired, [])


if __name__ == "__main__":
    unittest.main()

