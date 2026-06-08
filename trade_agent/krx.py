from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any


class KrxDataError(RuntimeError):
    pass


@dataclass(frozen=True)
class KrxOpenApiClient:
    api_key: str
    base_url: str = "https://openapi.krx.co.kr"

    @classmethod
    def from_env(cls) -> "KrxOpenApiClient":
        api_key = os.getenv("KRX_API_KEY")
        if not api_key:
            raise ValueError("KRX_API_KEY is required")
        return cls(api_key=api_key)

    def request_json(self, path: str, params: dict[str, str] | None = None) -> dict[str, Any]:
        query = dict(params or {})
        query["AUTH_KEY"] = self.api_key
        url = f"{self.base_url.rstrip('/')}/{path.lstrip('/')}?{urllib.parse.urlencode(query)}"
        request = urllib.request.Request(url, method="GET")
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                return json.loads(response.read().decode("utf-8"))
        except (OSError, TimeoutError, json.JSONDecodeError) as exc:
            raise KrxDataError(f"KRX data request failed: {exc}") from exc

