from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ScheduledJob:
    key: str
    run_at: dt.datetime
    briefing_period: str


class AlwaysOnSchedule:
    def jobs_for_date(self, date: dt.date) -> list[ScheduledJob]:
        jobs: list[ScheduledJob] = []
        if date.weekday() < 5:
            jobs.extend(
                [
                    self._job(date, "장초반_분석", dt.time(9, 20), "daily"),
                    self._job(date, "오전_재분석", dt.time(11, 20), "daily"),
                    self._job(date, "마감전_위험점검", dt.time(14, 50), "daily"),
                    self._job(date, "일일_브리핑", dt.time(18, 10), "daily"),
                ]
            )
            if date.weekday() == 4:
                jobs.append(self._job(date, "주간_브리핑", dt.time(18, 20), "weekly"))
            if _is_last_business_day(date):
                jobs.append(self._job(date, "월간_브리핑", dt.time(18, 30), "monthly"))
        else:
            jobs.append(self._job(date, "주말_자료점검", dt.time(10, 0), "daily"))
        return jobs

    @staticmethod
    def _job(
        date: dt.date,
        key: str,
        run_time: dt.time,
        briefing_period: str,
    ) -> ScheduledJob:
        return ScheduledJob(
            key=key,
            run_at=dt.datetime.combine(date, run_time),
            briefing_period=briefing_period,
        )


@dataclass(frozen=True)
class ServiceConfig:
    repo_root: Path
    state_file: Path
    heartbeat_file: Path
    log_file: Path
    output_dir: Path
    poll_seconds: int = 30
    grace_minutes: int = 20
    use_local_llm: bool = True
    live_news: bool = False
    model: str = "llama3.1:8b"
    ollama_url: str = "http://localhost:11434/api/chat"
    data: str = "data/sample_kr_prices.csv"
    news: str = "data/sample_news.json"
    universe_file: str = "data/universe_kr_sample.csv"


class AlwaysOnTradingService:
    def __init__(
        self,
        config: ServiceConfig,
        schedule: AlwaysOnSchedule | None = None,
    ):
        self.config = config
        self.schedule = schedule or AlwaysOnSchedule()
        self.completed = self._load_completed()
        self.stop_file = config.state_file.parent / "STOP_AGENT"

    def run_forever(self, *, run_now: bool = False) -> None:
        self._write_log("24시간 상주 에이전트를 시작합니다")
        if run_now:
            self.run_once()

        while True:
            now = dt.datetime.now()
            self._write_heartbeat(now)
            if self.stop_file.exists():
                self._write_log(f"중지 파일을 확인해 종료합니다: {self.stop_file}")
                return

            for job in self.due_jobs(now):
                self.run_job(job)
            time.sleep(max(self.config.poll_seconds, 5))

    def run_once(self) -> int:
        return self.run_job(
            ScheduledJob(
                key="수동_즉시실행",
                run_at=dt.datetime.now(),
                briefing_period="daily",
            )
        )

    def due_jobs(self, now: dt.datetime) -> list[ScheduledJob]:
        grace = dt.timedelta(minutes=self.config.grace_minutes)
        due: list[ScheduledJob] = []
        for job in self.schedule.jobs_for_date(now.date()):
            job_id = self._job_id(job)
            if job_id in self.completed:
                continue
            if job.run_at <= now <= job.run_at + grace:
                due.append(job)
        return due

    def run_job(self, job: ScheduledJob) -> int:
        output_json = self.config.output_dir / (
            f"{job.run_at:%Y%m%d_%H%M}_{job.key}.json"
        )
        command = [
            sys.executable,
            "-m",
            "trade_agent",
            "harness-run",
            "--data",
            self.config.data,
            "--news",
            self.config.news,
            "--universe-file",
            self.config.universe_file,
            "--briefing-period",
            job.briefing_period,
            "--output-json",
            str(output_json),
        ]
        if self.config.use_local_llm:
            command.extend(
                [
                    "--use-local-llm",
                    "--model",
                    self.config.model,
                    "--ollama-url",
                    self.config.ollama_url,
                ]
            )
        if self.config.live_news:
            command.append("--live-news")

        self._write_log(f"작업 시작: {job.key} ({job.run_at:%Y-%m-%d %H:%M})")
        child_env = os.environ.copy()
        child_env["PYTHONIOENCODING"] = "utf-8"
        child_env["PYTHONUTF8"] = "1"
        result = subprocess.run(
            command,
            cwd=self.config.repo_root,
            env=child_env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if result.stdout:
            self._write_log(result.stdout.rstrip())
        if result.stderr:
            self._write_log(f"표준 오류:\n{result.stderr.rstrip()}")

        if result.returncode == 0:
            self.completed.add(self._job_id(job))
            self._save_completed()
            self._write_log(f"작업 완료: {job.key}")
        else:
            self._write_log(f"작업 실패: {job.key}, 종료 코드={result.returncode}")
        return result.returncode

    def _load_completed(self) -> set[str]:
        if not self.config.state_file.exists():
            return set()
        try:
            payload = json.loads(self.config.state_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return set()
        return {str(item) for item in payload.get("completed_jobs", [])}

    def _save_completed(self) -> None:
        self.config.state_file.parent.mkdir(parents=True, exist_ok=True)
        today_prefix = dt.date.today().isoformat()
        self.completed = {
            item
            for item in self.completed
            if item.startswith(today_prefix)
        }
        self.config.state_file.write_text(
            json.dumps(
                {"completed_jobs": sorted(self.completed)},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

    def _write_heartbeat(self, now: dt.datetime) -> None:
        self.config.heartbeat_file.parent.mkdir(parents=True, exist_ok=True)
        self.config.heartbeat_file.write_text(
            json.dumps(
                {
                    "상태": "실행 중",
                    "프로세스_ID": os.getpid(),
                    "최근_확인_시각": now.isoformat(),
                    "수동_승인": "필수",
                    "실제_주문": "비활성화",
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

    def _write_log(self, message: str) -> None:
        self.config.log_file.parent.mkdir(parents=True, exist_ok=True)
        timestamp = dt.datetime.now().isoformat(timespec="seconds")
        with self.config.log_file.open("a", encoding="utf-8") as file:
            file.write(f"[{timestamp}] {message}\n")

    @staticmethod
    def _job_id(job: ScheduledJob) -> str:
        return f"{job.run_at.date().isoformat()}:{job.key}"


def _is_last_business_day(date: dt.date) -> bool:
    next_day = date + dt.timedelta(days=1)
    while next_day.weekday() >= 5:
        next_day += dt.timedelta(days=1)
    return next_day.month != date.month
