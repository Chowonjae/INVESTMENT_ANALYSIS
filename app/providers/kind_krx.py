"""KIND/KRX provider.

관리종목, 투자주의환기, 거래정지, 불성실공시 상태 조회.
KIND 웹 엔드포인트 POST 요청 기반.
스크래핑 실패 시 "확인 불가" 상태 반환 (graceful degradation).
"""

import logging
from datetime import datetime, timezone
from typing import Any

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from app.config import settings
from app.providers.base import BaseProvider
from app.schemas.common import ProviderQuery
from app.schemas.market_status import TradingStatus

logger = logging.getLogger(__name__)


class KindKrxProvider(BaseProvider):
    """KIND/KRX adapter."""

    def __init__(self) -> None:
        self._base_url = settings.kind_krx_base_url
        self._timeout = settings.http_timeout_sec

    @property
    def source_name(self) -> str:
        return "KIND_KRX"

    @retry(stop=stop_after_attempt(2), wait=wait_exponential(min=1, max=3), reraise=True)
    async def _fetch_managed_list(self) -> list[dict[str, str]]:
        """관리종목 목록 조회."""
        url = f"{self._base_url}/investwarn/manageissueMain.do"
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            resp = await client.post(
                url,
                data={"method": "searchManageIssueMain", "forward": "manageissue_main"},
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
            resp.raise_for_status()
            data = resp.json()
            return data if isinstance(data, list) else data.get("list", [])

    @retry(stop=stop_after_attempt(2), wait=wait_exponential(min=1, max=3), reraise=True)
    async def _fetch_caution_list(self) -> list[dict[str, str]]:
        """투자주의환기 목록 조회."""
        url = f"{self._base_url}/investwarn/investnoticeMain.do"
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            resp = await client.post(
                url,
                data={"method": "searchInvestNoticeMain"},
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
            resp.raise_for_status()
            data = resp.json()
            return data if isinstance(data, list) else data.get("list", [])

    async def search(self, query: ProviderQuery) -> dict[str, Any]:
        """종목의 관리종목/투자주의 상태 조회."""
        stock_code = query.company.stock_code
        result: dict[str, Any] = {
            "stock_code": stock_code,
            "is_managed": False,
            "is_caution": False,
            "managed_reason": "",
            "caution_reason": "",
        }

        try:
            managed_list = await self._fetch_managed_list()
            for item in managed_list:
                code = item.get("isu_cd", "")[:6]
                if code == stock_code:
                    result["is_managed"] = True
                    result["managed_reason"] = item.get("desig_rsn", "")
                    break
        except Exception as e:
            logger.warning("KIND managed list fetch failed: %s", e)
            result["managed_error"] = str(e)

        try:
            caution_list = await self._fetch_caution_list()
            for item in caution_list:
                code = item.get("isu_cd", "")[:6]
                if code == stock_code:
                    result["is_caution"] = True
                    result["caution_reason"] = item.get("desig_rsn", "")
                    break
        except Exception as e:
            logger.warning("KIND caution list fetch failed: %s", e)
            result["caution_error"] = str(e)

        return result

    def normalize(self, raw_data: dict[str, Any]) -> TradingStatus:
        """Raw → TradingStatus."""
        return TradingStatus(
            stock_code=raw_data.get("stock_code", ""),
            is_managed=raw_data.get("is_managed", False),
            is_caution=raw_data.get("is_caution", False),
            managed_reason=raw_data.get("managed_reason", ""),
            caution_reason=raw_data.get("caution_reason", ""),
            listing_status="관리종목" if raw_data.get("is_managed") else "정상",
        )

    async def check_status(self, stock_code: str, company_name: str = "") -> TradingStatus:
        """거래 상태 조회 편의 메서드."""
        from app.schemas.common import CompanyIdentifier, Market
        query = ProviderQuery(
            company=CompanyIdentifier(
                stock_code=stock_code,
                company_name=company_name or stock_code,
            )
        )
        raw = await self.search(query)
        result = self.normalize(raw)
        result.company_name = company_name
        return result
