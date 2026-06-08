from __future__ import annotations


ACTION_LABELS = {
    "BUY": "매수",
    "SELL": "매도",
    "HOLD": "보류",
}

PERIOD_LABELS = {
    "daily": "일일",
    "weekly": "주간",
    "monthly": "월간",
    "all": "전체",
}

UNIVERSE_LABELS = {
    "kospi200": "코스피200",
    "kosdaq150": "코스닥150",
}


def action_label(action: str) -> str:
    return ACTION_LABELS.get(action.upper(), action)


def period_label(period: str) -> str:
    return PERIOD_LABELS.get(period.lower(), period)


def universe_label(universe: str) -> str:
    return UNIVERSE_LABELS.get(universe.lower(), universe)

