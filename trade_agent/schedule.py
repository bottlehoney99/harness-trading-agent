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
            TradingWindow("장초반 점검", dt.time(9, 20), "장 초반 급변동이 일부 진정되는 시간"),
            TradingWindow("오전 흐름 재점검", dt.time(11, 20), "오전 추세와 뉴스 영향이 드러나는 시간"),
            TradingWindow("마감 전 위험 점검", dt.time(14, 50), "마감 전 유동성을 활용해 포지션을 점검하는 시간"),
        ]
