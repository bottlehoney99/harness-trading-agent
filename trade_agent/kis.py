from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any

KIS_DEMO_BASE_URL = "https://openapivts.koreainvestment.com:29443"
KIS_REAL_BASE_URL = "https://openapi.koreainvestment.com:9443"


class KisApiError(RuntimeError):
    pass


@dataclass(frozen=True)
class KisConfig:
    env: str
    app_key: str
    app_secret: str
    account_no: str
    account_product_code: str = "01"
    base_url: str | None = None

    @classmethod
    def from_env(cls) -> "KisConfig":
        env = os.getenv("KIS_ENV", "demo").lower()
        if env not in {"demo", "real"}:
            raise ValueError("KIS_ENV must be demo or real")

        return cls(
            env=env,
            app_key=_required_env("KIS_APP_KEY"),
            app_secret=_required_env("KIS_APP_SECRET"),
            account_no=_required_env("KIS_ACCOUNT_NO"),
            account_product_code=os.getenv("KIS_ACCOUNT_PRODUCT_CODE", "01"),
            base_url=os.getenv("KIS_BASE_URL"),
        )

    @property
    def resolved_base_url(self) -> str:
        if self.base_url:
            return self.base_url.rstrip("/")
        return KIS_REAL_BASE_URL if self.env == "real" else KIS_DEMO_BASE_URL


class KisDomesticStockClient:
    """Small guarded REST client for KIS domestic-stock APIs.

    Order submission is dry-run by default. Real API order submission requires
    explicit environment confirmation to reduce accidental live orders.
    """

    def __init__(self, config: KisConfig):
        self.config = config
        self._access_token: str | None = None

    def get_access_token(self) -> str:
        if self._access_token:
            return self._access_token

        body = {
            "grant_type": "client_credentials",
            "appkey": self.config.app_key,
            "appsecret": self.config.app_secret,
        }
        response = self._request("POST", "/oauth2/tokenP", body=body, auth=False)
        token = response.get("access_token")
        if not token:
            raise KisApiError("KIS token response did not include access_token")
        self._access_token = str(token)
        return self._access_token

    def inquire_price(self, symbol: str, market_division: str = "J") -> dict[str, Any]:
        return self._request(
            "GET",
            "/uapi/domestic-stock/v1/quotations/inquire-price",
            tr_id="FHKST01010100",
            query={
                "FID_COND_MRKT_DIV_CODE": market_division,
                "FID_INPUT_ISCD": symbol,
            },
        )

    def inquire_daily_prices(
        self,
        *,
        symbol: str,
        start_date: str,
        end_date: str,
        period: str = "D",
        adjusted: bool = True,
        market_division: str = "J",
    ) -> dict[str, Any]:
        return self._request(
            "GET",
            "/uapi/domestic-stock/v1/quotations/inquire-daily-itemchartprice",
            tr_id="FHKST03010100",
            query={
                "FID_COND_MRKT_DIV_CODE": market_division,
                "FID_INPUT_ISCD": symbol,
                "FID_INPUT_DATE_1": start_date,
                "FID_INPUT_DATE_2": end_date,
                "FID_PERIOD_DIV_CODE": period,
                "FID_ORG_ADJ_PRC": "0" if adjusted else "1",
            },
        )

    def inquire_balance(self) -> dict[str, Any]:
        tr_id = "VTTC8434R" if self.config.env == "demo" else "TTTC8434R"
        return self._request(
            "GET",
            "/uapi/domestic-stock/v1/trading/inquire-balance",
            tr_id=tr_id,
            query={
                "CANO": self.config.account_no,
                "ACNT_PRDT_CD": self.config.account_product_code,
                "AFHR_FLPR_YN": "N",
                "OFL_YN": "",
                "INQR_DVSN": "02",
                "UNPR_DVSN": "01",
                "FUND_STTL_ICLD_YN": "N",
                "FNCG_AMT_AUTO_RDPT_YN": "N",
                "PRCS_DVSN": "00",
                "CTX_AREA_FK100": "",
                "CTX_AREA_NK100": "",
            },
        )

    def place_cash_order(
        self,
        *,
        side: str,
        symbol: str,
        quantity: int,
        price: int,
        order_type: str = "00",
        exchange_id: str = "KRX",
        dry_run: bool = True,
    ) -> dict[str, Any]:
        side = side.lower()
        if side not in {"buy", "sell"}:
            raise ValueError("side must be buy or sell")
        if quantity <= 0:
            raise ValueError("quantity must be positive")
        if price < 0:
            raise ValueError("price must be non-negative")

        body = {
            "CANO": self.config.account_no,
            "ACNT_PRDT_CD": self.config.account_product_code,
            "PDNO": symbol,
            "ORD_DVSN": order_type,
            "ORD_QTY": str(quantity),
            "ORD_UNPR": str(price),
            "EXCG_ID_DVSN_CD": exchange_id,
            "SLL_TYPE": "01" if side == "sell" else "",
            "CNDT_PRIC": "",
        }
        tr_id = _order_tr_id(env=self.config.env, side=side)
        if dry_run:
            return {"dry_run": True, "tr_id": tr_id, "body": body}

        _assert_order_confirmation(self.config.env)
        return self._request(
            "POST",
            "/uapi/domestic-stock/v1/trading/order-cash",
            tr_id=tr_id,
            body=body,
            include_hashkey=True,
        )

    def _request(
        self,
        method: str,
        path: str,
        *,
        tr_id: str | None = None,
        query: dict[str, str] | None = None,
        body: dict[str, Any] | None = None,
        auth: bool = True,
        include_hashkey: bool = False,
    ) -> dict[str, Any]:
        url = f"{self.config.resolved_base_url}{path}"
        if query:
            url = f"{url}?{urllib.parse.urlencode(query)}"

        payload = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {
            "Content-Type": "application/json; charset=utf-8",
            "appkey": self.config.app_key,
            "appsecret": self.config.app_secret,
        }
        if tr_id:
            headers["tr_id"] = tr_id
        if auth:
            headers["authorization"] = f"Bearer {self.get_access_token()}"
        if include_hashkey and body is not None:
            headers["hashkey"] = self._hashkey(body)

        request = urllib.request.Request(url, data=payload, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                return json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise KisApiError(f"KIS API request failed: {method} {path}: {exc}") from exc

    def _hashkey(self, body: dict[str, Any]) -> str:
        response = self._request("POST", "/uapi/hashkey", body=body, auth=False)
        value = response.get("HASH") or response.get("hash")
        if not value:
            raise KisApiError("KIS hashkey response did not include HASH")
        return str(value)


def _required_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise ValueError(f"{name} environment variable is required")
    return value


def _order_tr_id(*, env: str, side: str) -> str:
    if env == "demo":
        return "VTTC0012U" if side == "buy" else "VTTC0011U"
    return "TTTC0012U" if side == "buy" else "TTTC0011U"


def _assert_order_confirmation(env: str) -> None:
    if os.getenv("KIS_ENABLE_API_ORDERS") != "YES_I_UNDERSTAND":
        raise PermissionError("set KIS_ENABLE_API_ORDERS=YES_I_UNDERSTAND to submit API orders")
    if env == "real" and os.getenv("KIS_ENABLE_REAL_ORDERS") != "YES_I_UNDERSTAND":
        raise PermissionError("set KIS_ENABLE_REAL_ORDERS=YES_I_UNDERSTAND to submit real orders")

