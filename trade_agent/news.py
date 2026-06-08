from __future__ import annotations

import datetime as dt
import html
import json
import os
import re
import urllib.parse
import urllib.request
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from typing import Any

from .models import NewsItem, NewsReport

POSITIVE_WORDS = {
    "수주",
    "호실적",
    "성장",
    "상승",
    "흑자",
    "증가",
    "계약",
    "신제품",
    "배당",
}
NEGATIVE_WORDS = {
    "적자",
    "하락",
    "감소",
    "소송",
    "리콜",
    "규제",
    "부진",
    "경고",
    "손실",
}


class NewsSourceError(RuntimeError):
    pass


@dataclass(frozen=True)
class NaverNewsSource:
    client_id: str
    client_secret: str
    endpoint: str = "https://openapi.naver.com/v1/search/news.json"

    @classmethod
    def from_env(cls) -> "NaverNewsSource":
        client_id = os.getenv("NAVER_CLIENT_ID")
        client_secret = os.getenv("NAVER_CLIENT_SECRET")
        if not client_id or not client_secret:
            raise ValueError("NAVER_CLIENT_ID and NAVER_CLIENT_SECRET are required")
        return cls(client_id=client_id, client_secret=client_secret)

    def search(self, query: str, limit: int = 5) -> list[NewsItem]:
        params = urllib.parse.urlencode(
            {
                "query": query,
                "display": max(min(limit, 100), 1),
                "start": 1,
                "sort": "date",
            }
        )
        request = urllib.request.Request(
            f"{self.endpoint}?{params}",
            headers={
                "X-Naver-Client-Id": self.client_id,
                "X-Naver-Client-Secret": self.client_secret,
            },
            method="GET",
        )
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (OSError, TimeoutError, json.JSONDecodeError) as exc:
            raise NewsSourceError(f"Naver news request failed: {exc}") from exc
        return parse_naver_news(payload, limit=limit)


@dataclass(frozen=True)
class DartDisclosureSource:
    api_key: str
    endpoint: str = "https://opendart.fss.or.kr/api/list.json"

    @classmethod
    def from_env(cls) -> "DartDisclosureSource":
        api_key = os.getenv("DART_API_KEY")
        if not api_key:
            raise ValueError("DART_API_KEY is required")
        return cls(api_key=api_key)

    def search(
        self,
        *,
        symbol: str,
        start_date: str,
        end_date: str,
        limit: int = 5,
    ) -> list[NewsItem]:
        params = urllib.parse.urlencode(
            {
                "crtfc_key": self.api_key,
                "bgn_de": start_date,
                "end_de": end_date,
                "sort": "date",
                "sort_mth": "desc",
                "page_no": 1,
                "page_count": max(min(limit, 100), 1),
                "corp_cls": "Y,K",
            }
        )
        request = urllib.request.Request(f"{self.endpoint}?{params}", method="GET")
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (OSError, TimeoutError, json.JSONDecodeError) as exc:
            raise NewsSourceError(f"DART disclosure request failed: {exc}") from exc
        return parse_dart_disclosures(payload, symbol=symbol, limit=limit)


class NewsCollectorAgent:
    def __init__(
        self,
        *,
        naver: NaverNewsSource | None = None,
        dart: DartDisclosureSource | None = None,
    ):
        self.naver = naver
        self.dart = dart

    def collect(
        self,
        symbols: list[str],
        names: dict[str, str] | None = None,
        *,
        start_date: str,
        end_date: str,
    ) -> dict[str, NewsReport]:
        reports: dict[str, NewsReport] = {}
        names = names or {}
        for symbol in symbols:
            items: list[NewsItem] = []
            query = f"{names.get(symbol, symbol)} 주가 실적 수주"
            if self.naver:
                items.extend(self.naver.search(query, limit=5))
            if self.dart:
                items.extend(
                    self.dart.search(
                        symbol=symbol,
                        start_date=start_date,
                        end_date=end_date,
                        limit=5,
                    )
                )
            reports[symbol] = score_news(symbol, items)
        return reports


def parse_naver_news(payload: dict[str, Any], *, limit: int) -> list[NewsItem]:
    items: list[NewsItem] = []
    for row in payload.get("items", [])[:limit]:
        title = clean_text(str(row.get("title", "")))
        summary = clean_text(str(row.get("description", "")))
        url = str(row.get("originallink") or row.get("link") or "")
        published_at = parse_news_datetime(str(row.get("pubDate", "")))
        items.append(
            NewsItem(
                source="naver-news",
                title=title,
                url=url,
                published_at=published_at,
                summary=summary,
            )
        )
    return items


def parse_dart_disclosures(payload: dict[str, Any], *, symbol: str, limit: int) -> list[NewsItem]:
    items: list[NewsItem] = []
    for row in payload.get("list", [])[:limit]:
        stock_code = str(row.get("stock_code", ""))
        if stock_code and stock_code != symbol:
            continue
        receipt_no = str(row.get("rcept_no", ""))
        title = clean_text(str(row.get("report_nm", "")))
        corp_name = clean_text(str(row.get("corp_name", "")))
        published = str(row.get("rcept_dt", ""))
        published_at = None
        if len(published) == 8:
            published_at = dt.datetime.strptime(published, "%Y%m%d")
        items.append(
            NewsItem(
                source="dart-disclosure",
                title=f"{corp_name} {title}".strip(),
                url=f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={receipt_no}" if receipt_no else "",
                published_at=published_at,
                summary=str(row.get("rm", "")),
            )
        )
    return items


def score_news(symbol: str, items: list[NewsItem]) -> NewsReport:
    raw_score = 0
    for item in items:
        text = f"{item.title} {item.summary}"
        raw_score += sum(1 for word in POSITIVE_WORDS if word in text)
        raw_score -= sum(1 for word in NEGATIVE_WORDS if word in text)

    score = max(min(raw_score / 5, 1.0), -1.0)
    confidence = min(0.35 + 0.1 * len(items), 0.85)
    if not items:
        confidence = 0.0
    rationale = "no external evidence"
    if score > 0.15:
        rationale = "positive keywords dominate"
    elif score < -0.15:
        rationale = "negative keywords dominate"
    return NewsReport(
        symbol=symbol,
        score=score,
        confidence=confidence,
        evidence=items,
        rationale=rationale,
    )


def clean_text(value: str) -> str:
    value = re.sub(r"<[^>]+>", " ", value)
    value = html.unescape(value)
    return re.sub(r"\s+", " ", value).strip()


def parse_news_datetime(value: str) -> dt.datetime | None:
    if not value:
        return None
    try:
        return parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None

