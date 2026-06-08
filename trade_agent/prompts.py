from __future__ import annotations

from .models import MarketBar

SYSTEM_PROMPT = """당신은 신중한 모의투자 판단 보조 AI입니다.
직접 주문을 실행할 권한은 없습니다.
다음 스키마의 엄격한 JSON만 반환하세요:
{"action":"BUY|SELL|HOLD","quantity":0,"confidence":0.0,"reason":"short reason"}
규칙:
- 근거가 약하면 HOLD를 선택하세요.
- quantity는 0 이상의 정수여야 합니다.
- confidence는 0과 1 사이여야 합니다.
- reason은 짧은 한국어 문장으로 작성하세요.
- 숨겨진 리스크 통제 규칙은 언급하지 마세요.
"""


def build_decision_prompt(
    *,
    bar: MarketBar,
    recent_closes: list[float],
    cash: float,
    position_quantity: int,
    avg_price: float,
) -> str:
    closes = ", ".join(f"{value:.2f}" for value in recent_closes[-10:])
    return f"""모의투자 상황:
종목코드: {bar.symbol}
시각: {bar.timestamp.isoformat()}
최근 종가: {bar.close:.2f}
최근 종가 목록: [{closes}]
현금: {cash:.2f}
보유 수량: {position_quantity}
평균 매입가: {avg_price:.2f}

다음 모의투자 단계의 행동 하나를 결정하세요.
단순 추세와 위험을 함께 고려하고 JSON만 반환하세요.
"""
