from __future__ import annotations

import datetime as dt
from dataclasses import dataclass


@dataclass(frozen=True)
class TradingWindow:
    label: str
    time: dt.time
    reason: str


class VolatilityScheduleAgent:
    def default_windows(self) -> list[TradingWindow]:
        return [
            TradingWindow("open_followup", dt.time(9, 20), "open volatility has started to settle"),
            TradingWindow("midday_recheck", dt.time(11, 20), "morning trend and news flow are visible"),
            TradingWindow("close_risk_check", dt.time(14, 50), "pre-close liquidity is available for review"),
        ]

