"""ECOS (한국은행 경제통계) provider.

기준금리, 환율, 소비자물가지수 등 거시경제 지표 조회.
"""

import logging
import time
from datetime import datetime, timezone, timedelta
from typing import Any

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from app.config import settings
from app.providers.base import BaseProvider
from app.schemas.common import ProviderQuery
from app.schemas.macro import MacroDataResult, MacroIndicator, MacroSnapshot

logger = logging.getLogger(__name__)

# 주요 통계 시리즈
STAT_SERIES = {
    "base_rate": {
        "stat_code": "722Y001",
        "item_code": "0101000",
        "period": "D",
        "name": "기준금리",
    },
    "usd_krw": {
        "stat_code": "731Y003",
        "item_code": "0000001",
        "period": "D",
        "name": "원/달러 환율",
    },
    "cpi_yoy": {
        "stat_code": "901Y009",
        "item_code": "0",
        "period": "M",
        "name": "소비자물가지수 전년동월비",
    },
}


class EcosProvider(BaseProvider):
    """ECOS API adapter."""

    def __init__(self) -> None:
        self._base_url = settings.ecos_base_url
        self._api_key = settings.ecos_api_key
        self._timeout = settings.http_timeout_sec

    @property
    def source_name(self) -> str:
        return "ECOS"

    def _check_configured(self) -> None:
        if not self._api_key:
            raise ValueError("ECOS API key not configured. Set ECOS_API_KEY in .env")

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=5), reraise=True)
    async def _fetch_stat(
        self,
        stat_code: str,
        item_code: str,
        period: str,
        start_date: str,
        end_date: str,
    ) -> list[dict[str, Any]]:
        """ECOS StatisticSearch API 호출."""
        url = (
            f"{self._base_url}/StatisticSearch"
            f"/{self._api_key}/json/kr/1/10"
            f"/{stat_code}/{period}/{start_date}/{end_date}"
            f"/{item_code}"
        )
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            logger.debug("ECOS request: stat_code=%s item=%s period=%s", stat_code, item_code, period)
            t0 = time.perf_counter()
            resp = await client.get(url)
            elapsed_ms = (time.perf_counter() - t0) * 1000
            resp.raise_for_status()
            data = resp.json()

        rows = data.get("StatisticSearch", {}).get("row", [])
        rows = rows if isinstance(rows, list) else []
        logger.info(
            "ECOS response: stat_code=%s rows=%d elapsed=%.0fms",
            stat_code, len(rows), elapsed_ms,
        )
        return rows

    async def search(self, query: ProviderQuery) -> dict[str, Any]:
        """기본 search: 모든 주요 지표 한번에 조회."""
        self._check_configured()
        results: dict[str, Any] = {}
        end_date = datetime.now().strftime("%Y%m%d")
        start_monthly = (datetime.now() - timedelta(days=90)).strftime("%Y%m")
        start_daily = (datetime.now() - timedelta(days=30)).strftime("%Y%m%d")

        for key, series in STAT_SERIES.items():
            try:
                start = start_monthly if series["period"] == "M" else start_daily
                end = datetime.now().strftime("%Y%m") if series["period"] == "M" else end_date
                rows = await self._fetch_stat(
                    series["stat_code"],
                    series["item_code"],
                    series["period"],
                    start,
                    end,
                )
                results[key] = rows
            except Exception as e:
                logger.warning("ECOS %s fetch failed: %s", key, e)
                results[key] = []

        return results

    def normalize(self, raw_data: dict[str, Any]) -> MacroDataResult:
        """Raw → MacroDataResult."""
        indicators: list[MacroIndicator] = []
        for key, rows in raw_data.items():
            if not isinstance(rows, list):
                continue
            for row in rows:
                indicators.append(MacroIndicator(
                    stat_code=row.get("STAT_CODE", ""),
                    stat_name=row.get("STAT_NAME", ""),
                    item_code=row.get("ITEM_CODE1", ""),
                    item_name=row.get("ITEM_NAME1", ""),
                    time=row.get("TIME", ""),
                    value=_safe_float(row.get("DATA_VALUE")),
                    unit=row.get("UNIT_NAME", ""),
                ))
        return MacroDataResult(indicators=indicators)

    async def get_macro_snapshot(self) -> MacroSnapshot:
        """주요 거시 지표 스냅샷 조회."""
        self._check_configured()
        raw = await self.search(ProviderQuery(
            company=_dummy_company(),
        ))

        snapshot = MacroSnapshot()

        # 각 시리즈의 최신 값 추출
        for key, rows in raw.items():
            if not rows:
                continue
            latest = rows[-1] if isinstance(rows, list) else None
            if not latest:
                continue
            val = _safe_float(latest.get("DATA_VALUE"))
            time_str = latest.get("TIME", "")

            if key == "base_rate" and val is not None:
                snapshot.base_rate = val
                snapshot.as_of = time_str
            elif key == "usd_krw" and val is not None:
                snapshot.usd_krw = val
                if not snapshot.as_of:
                    snapshot.as_of = time_str
            elif key == "cpi_yoy" and val is not None:
                snapshot.cpi_yoy = val

        return snapshot


def _safe_float(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        return float(str(val).replace(",", ""))
    except (ValueError, TypeError):
        return None


def _dummy_company():
    """ECOS는 기업 무관, ProviderQuery 필수 필드 충족용."""
    from app.schemas.common import CompanyIdentifier
    return CompanyIdentifier(stock_code="000000", company_name="MACRO")
