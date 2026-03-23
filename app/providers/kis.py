"""한국투자 Open API provider.

현재가, 기간별 시세 조회.
OAuth 토큰 관리 (in-memory cache, 자동 갱신).
"""

import logging
import time
from datetime import date, datetime, timezone
from typing import Any

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from app.config import settings
from app.providers.base import BaseProvider
from app.schemas.common import ProviderQuery
from app.schemas.financial import DailyPrice, PriceHistory, StockPrice

logger = logging.getLogger(__name__)


class _TokenCache:
    """KIS OAuth 토큰 in-memory 캐시."""
    token: str = ""
    expires_at: datetime = datetime.min.replace(tzinfo=timezone.utc)

    @property
    def is_valid(self) -> bool:
        return bool(self.token) and datetime.now(timezone.utc) < self.expires_at


_token_cache = _TokenCache()


class KisProvider(BaseProvider):
    """한국투자 Open API adapter."""

    def __init__(self) -> None:
        self._base_url = settings.kis_base_url
        self._app_key = settings.kis_app_key
        self._app_secret = settings.kis_app_secret
        self._timeout = settings.http_timeout_sec

    @property
    def source_name(self) -> str:
        return "KIS"

    def _check_configured(self) -> None:
        if not self._app_key or not self._app_secret:
            raise ValueError("KIS API key not configured. Set KIS_APP_KEY and KIS_APP_SECRET in .env")

    async def _get_token(self) -> str:
        """OAuth 토큰 조회. 캐시 유효하면 재사용, 아니면 갱신."""
        if _token_cache.is_valid:
            return _token_cache.token

        async with httpx.AsyncClient(timeout=self._timeout) as client:
            resp = await client.post(
                f"{self._base_url}/oauth2/tokenP",
                json={
                    "grant_type": "client_credentials",
                    "appkey": self._app_key,
                    "appsecret": self._app_secret,
                },
            )
            resp.raise_for_status()
            data = resp.json()

        _token_cache.token = data["access_token"]
        # 토큰 만료 시간 파싱 (KIS format: "2026-03-24 09:00:00")
        try:
            expires_str = data.get("access_token_token_expired", "")
            _token_cache.expires_at = datetime.strptime(
                expires_str, "%Y-%m-%d %H:%M:%S"
            ).replace(tzinfo=timezone.utc)
        except (ValueError, KeyError):
            from datetime import timedelta
            _token_cache.expires_at = datetime.now(timezone.utc) + timedelta(
                seconds=settings.kis_token_cache_sec
            )

        logger.info("KIS token refreshed, expires at %s", _token_cache.expires_at)
        return _token_cache.token

    def _headers(self, token: str, tr_id: str) -> dict[str, str]:
        return {
            "authorization": f"Bearer {token}",
            "appkey": self._app_key,
            "appsecret": self._app_secret,
            "tr_id": tr_id,
            "Content-Type": "application/json; charset=utf-8",
        }

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=5), reraise=True)
    async def _request(self, path: str, tr_id: str, params: dict) -> dict[str, Any]:
        token = await self._get_token()
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            logger.debug("KIS request: path=%s tr_id=%s", path, tr_id)
            t0 = time.perf_counter()
            resp = await client.get(
                f"{self._base_url}{path}",
                headers=self._headers(token, tr_id),
                params=params,
            )
            elapsed_ms = (time.perf_counter() - t0) * 1000
            resp.raise_for_status()
            data = resp.json()
            rt_cd = data.get("rt_cd", "?")
            logger.info(
                "KIS response: tr_id=%s rt_cd=%s elapsed=%.0fms",
                tr_id, rt_cd, elapsed_ms,
            )
            return data

    async def search(self, query: ProviderQuery) -> dict[str, Any]:
        """현재가 조회."""
        self._check_configured()
        market_code = "J" if query.company.market and query.company.market.value == "KOSPI" else "J"
        params = {
            "FID_COND_MRKT_DIV_CODE": market_code,
            "FID_INPUT_ISCD": query.company.stock_code,
        }
        return await self._request(
            "/uapi/domestic-stock/v1/quotations/inquire-price",
            "FHKST01010100",
            params,
        )

    def normalize(self, raw_data: dict[str, Any]) -> StockPrice:
        """KIS 현재가 응답 → StockPrice."""
        out = raw_data.get("output", {})
        return StockPrice(
            stock_code=out.get("stck_shrn_iscd", ""),
            price=_safe_int(out.get("stck_prpr", "0")),
            change=_safe_int(out.get("prdy_vrss", "0")),
            change_pct=_safe_float(out.get("prdy_ctrt", "0")),
            volume=_safe_int(out.get("acml_vol", "0")),
            trade_value=_safe_int(out.get("acml_tr_pbmn", "0")),
            market_cap=_safe_int(out.get("hts_avls", "0")),
            high=_safe_int(out.get("stck_hgpr", "0")),
            low=_safe_int(out.get("stck_lwpr", "0")),
            open_price=_safe_int(out.get("stck_oprc", "0")),
            prev_close=_safe_int(out.get("stck_sdpr", "0")),
        )

    async def get_current_price(self, stock_code: str, market: str = "KOSPI") -> StockPrice:
        """현재가 조회 편의 메서드."""
        self._check_configured()
        market_code = "J" if market == "KOSPI" else "Q"
        raw = await self._request(
            "/uapi/domestic-stock/v1/quotations/inquire-price",
            "FHKST01010100",
            {"FID_COND_MRKT_DIV_CODE": market_code, "FID_INPUT_ISCD": stock_code},
        )
        result = self.normalize(raw)
        result.stock_code = stock_code
        return result

    async def get_daily_prices(
        self, stock_code: str, market: str = "KOSPI"
    ) -> PriceHistory:
        """기간별 일봉 조회."""
        self._check_configured()
        market_code = "J" if market == "KOSPI" else "Q"
        raw = await self._request(
            "/uapi/domestic-stock/v1/quotations/inquire-daily-price",
            "FHKST01010400",
            {
                "FID_COND_MRKT_DIV_CODE": market_code,
                "FID_INPUT_ISCD": stock_code,
                "FID_PERIOD_DIV_CODE": "D",
                "FID_ORG_ADJ_PRC": "0",
            },
        )
        return self._normalize_daily(stock_code, raw)

    @staticmethod
    def _normalize_daily(stock_code: str, raw: dict[str, Any]) -> PriceHistory:
        prices: list[DailyPrice] = []
        for item in raw.get("output", []):
            try:
                dt = datetime.strptime(item.get("stck_bsop_date", ""), "%Y%m%d").date()
                prices.append(DailyPrice(
                    date=dt,
                    open_price=_safe_int(item.get("stck_oprc", "0")),
                    high=_safe_int(item.get("stck_hgpr", "0")),
                    low=_safe_int(item.get("stck_lwpr", "0")),
                    close=_safe_int(item.get("stck_clpr", "0")),
                    volume=_safe_int(item.get("acml_vol", "0")),
                    change_pct=_safe_float(item.get("prdy_ctrt", "0")),
                ))
            except (ValueError, KeyError):
                continue

        today = date.today()
        return PriceHistory(
            stock_code=stock_code,
            period_start=prices[-1].date if prices else today,
            period_end=prices[0].date if prices else today,
            prices=prices,
        )


def _safe_int(val: str) -> int:
    try:
        return int(val.replace(",", ""))
    except (ValueError, AttributeError):
        return 0


def _safe_float(val: str) -> float:
    try:
        return float(val.replace(",", ""))
    except (ValueError, AttributeError):
        return 0.0
