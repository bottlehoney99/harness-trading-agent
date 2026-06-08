from __future__ import annotations

import csv
import datetime as dt
import json
from pathlib import Path

from .models import MarketBar, NewsItem, NewsReport
from .news import score_news


def load_bars_csv(path: str | Path, symbol: str | None = None) -> list[MarketBar]:
    bars: list[MarketBar] = []
    with Path(path).open("r", encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        for row in reader:
            row_symbol = row["symbol"].upper()
            if symbol and row_symbol != symbol.upper():
                continue
            bars.append(
                MarketBar(
                    timestamp=_parse_timestamp(row["timestamp"]),
                    symbol=row_symbol,
                    open=float(row["open"]),
                    high=float(row["high"]),
                    low=float(row["low"]),
                    close=float(row["close"]),
                    volume=float(row["volume"]),
                )
            )
    return sorted(bars, key=lambda item: item.timestamp)


def load_bars_by_symbol(path: str | Path, symbols: list[str] | None = None) -> dict[str, list[MarketBar]]:
    allowed = {symbol.upper() for symbol in symbols} if symbols else None
    grouped: dict[str, list[MarketBar]] = {}
    for bar in load_bars_csv(path):
        if allowed is not None and bar.symbol.upper() not in allowed:
            continue
        grouped.setdefault(bar.symbol.upper(), []).append(bar)
    return {
        symbol: sorted(items, key=lambda item: item.timestamp)
        for symbol, items in grouped.items()
    }


def load_news_reports_json(path: str | Path) -> dict[str, NewsReport]:
    with Path(path).open("r", encoding="utf-8") as file:
        payload = json.load(file)

    reports: dict[str, NewsReport] = {}
    for row in payload:
        symbol = str(row["symbol"]).upper()
        items = [
            NewsItem(
                source=str(item.get("source", "sample")),
                title=str(item.get("title", "")),
                url=str(item.get("url", "")),
                published_at=_parse_optional_timestamp(item.get("published_at")),
                summary=str(item.get("summary", "")),
            )
            for item in row.get("items", [])
        ]
        reports[symbol] = score_news(symbol, items)
    return reports


def _parse_timestamp(value: str) -> dt.datetime:
    value = value.strip()
    if len(value) == 10:
        value = f"{value}T00:00:00"
    return dt.datetime.fromisoformat(value)


def _parse_optional_timestamp(value: object) -> dt.datetime | None:
    if not value:
        return None
    return _parse_timestamp(str(value))
