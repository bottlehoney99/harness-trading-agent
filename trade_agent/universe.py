from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class StockCandidate:
    symbol: str
    name: str
    universe: str
    market: str


def load_candidate_universe(
    path: str | Path,
    universes: set[str] | None = None,
) -> list[StockCandidate]:
    selected = {item.lower() for item in universes} if universes else None
    candidates: list[StockCandidate] = []
    with Path(path).open("r", encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        for row in reader:
            universe = str(row["universe"]).lower()
            if selected is not None and universe not in selected:
                continue
            candidates.append(
                StockCandidate(
                    symbol=str(row["symbol"]).zfill(6),
                    name=str(row["name"]),
                    universe=universe,
                    market=str(row["market"]),
                )
            )
    return candidates


def candidate_names(candidates: list[StockCandidate]) -> dict[str, str]:
    return {item.symbol: item.name for item in candidates}

