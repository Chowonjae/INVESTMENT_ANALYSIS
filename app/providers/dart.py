"""DART Open API provider.

재무제표, 공시 검색, 기업 개황 조회.
corp_code 매핑 (stock_code 6자리 → DART corp_code 8자리).
"""

import io
import logging
import time
import zipfile
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from typing import Any

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from app.config import settings
from app.providers.base import BaseProvider
from app.schemas.common import ProviderQuery
from app.schemas.financial import (
    DartFiling,
    DartFilingList,
    FinancialReport,
    FinancialStatement,
)

logger = logging.getLogger(__name__)

# DART 보고서 코드 → 라벨
REPORT_CODES = {
    "11011": "사업보고서",
    "11012": "반기보고서",
    "11013": "1분기보고서",
    "11014": "3분기보고서",
}

REPORT_TYPE_MAP = {
    "annual": "11011",
    "half": "11012",
    "q1": "11013",
    "q3": "11014",
}


class _CorpCodeCache:
    """DART corp_code 매핑 캐시 (stock_code → corp_code)."""
    _mapping: dict[str, str] = {}  # stock_code → corp_code
    _loaded: bool = False

    @classmethod
    def is_loaded(cls) -> bool:
        return cls._loaded

    @classmethod
    def get(cls, stock_code: str) -> str | None:
        return cls._mapping.get(stock_code)

    @classmethod
    def set_mapping(cls, mapping: dict[str, str]) -> None:
        cls._mapping = mapping
        cls._loaded = True


class DartProvider(BaseProvider):
    """DART Open API adapter."""

    def __init__(self) -> None:
        self._base_url = settings.dart_base_url
        self._api_key = settings.dart_api_key
        self._timeout = settings.http_timeout_sec

    @property
    def source_name(self) -> str:
        return "DART"

    def _check_configured(self) -> None:
        if not self._api_key:
            raise ValueError("DART API key not configured. Set DART_API_KEY in .env")

    async def _ensure_corp_codes(self) -> None:
        """corp_code 매핑이 없으면 DART에서 다운로드."""
        if _CorpCodeCache.is_loaded():
            return

        self._check_configured()
        url = f"{self._base_url}/corpCode.xml"
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.get(url, params={"crtfc_key": self._api_key})
            resp.raise_for_status()

        mapping: dict[str, str] = {}
        with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
            for name in zf.namelist():
                with zf.open(name) as f:
                    tree = ET.parse(f)
                    root = tree.getroot()
                    for corp in root.iter("list"):
                        corp_code = corp.findtext("corp_code", "")
                        stock_code = corp.findtext("stock_code", "")
                        if corp_code and stock_code and stock_code.strip():
                            mapping[stock_code.strip()] = corp_code.strip()

        _CorpCodeCache.set_mapping(mapping)
        logger.info("DART corp_code mapping loaded: %d entries", len(mapping))

    async def _resolve_corp_code(self, stock_code: str) -> str:
        """stock_code → corp_code 변환."""
        await self._ensure_corp_codes()
        corp_code = _CorpCodeCache.get(stock_code)
        if not corp_code:
            raise ValueError(f"DART corp_code not found for stock_code: {stock_code}")
        return corp_code

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=5), reraise=True)
    async def _request(self, endpoint: str, params: dict) -> dict[str, Any]:
        params["crtfc_key"] = self._api_key
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            logger.debug("DART request: endpoint=%s", endpoint)
            t0 = time.perf_counter()
            resp = await client.get(f"{self._base_url}/{endpoint}", params=params)
            elapsed_ms = (time.perf_counter() - t0) * 1000
            resp.raise_for_status()
            data = resp.json()
            status = data.get("status", "?")
            logger.info(
                "DART response: endpoint=%s status=%s elapsed=%.0fms",
                endpoint, status, elapsed_ms,
            )
            return data

    async def search(self, query: ProviderQuery) -> dict[str, Any]:
        """재무제표 조회 (기본 동작)."""
        self._check_configured()
        corp_code = await self._resolve_corp_code(query.company.stock_code)
        return await self._request("fnlttSinglAcntAll.json", {
            "corp_code": corp_code,
            "bsns_year": str(datetime.now().year - 1),
            "reprt_code": "11011",
            "fs_div": "CFS",
        })

    def normalize(self, raw_data: dict[str, Any]) -> FinancialReport:
        """DART 재무제표 응답 → FinancialReport."""
        items = raw_data.get("list", [])
        statements: list[FinancialStatement] = []
        for item in items:
            statements.append(FinancialStatement(
                account_name=item.get("account_nm", ""),
                current_amount=_parse_amount(item.get("thstrm_amount")),
                previous_amount=_parse_amount(item.get("frmtrm_amount")),
                consolidated=item.get("fs_div") == "CFS",
            ))

        first = items[0] if items else {}
        return FinancialReport(
            corp_code=first.get("corp_code", ""),
            stock_code=first.get("stock_code", ""),
            company_name=first.get("corp_name", ""),
            fiscal_year=first.get("bsns_year", ""),
            report_type=first.get("reprt_code", "11011"),
            report_type_label=REPORT_CODES.get(first.get("reprt_code", ""), ""),
            consolidated=first.get("fs_div") == "CFS",
            statements=statements,
        )

    async def get_financials(
        self,
        stock_code: str,
        fiscal_year: str = "",
        report_type: str = "annual",
        consolidated: bool = True,
    ) -> FinancialReport:
        """재무제표 조회 편의 메서드."""
        self._check_configured()
        corp_code = await self._resolve_corp_code(stock_code)
        year = fiscal_year or str(datetime.now().year - 1)
        reprt_code = REPORT_TYPE_MAP.get(report_type, "11011")
        fs_div = "CFS" if consolidated else "OFS"

        raw = await self._request("fnlttSinglAcntAll.json", {
            "corp_code": corp_code,
            "bsns_year": year,
            "reprt_code": reprt_code,
            "fs_div": fs_div,
        })
        return self.normalize(raw)

    async def search_filings(
        self, stock_code: str, days_back: int = 90
    ) -> DartFilingList:
        """공시 검색."""
        self._check_configured()
        corp_code = await self._resolve_corp_code(stock_code)
        end_date = datetime.now().strftime("%Y%m%d")
        start_date = (datetime.now() - timedelta(days=days_back)).strftime("%Y%m%d")

        raw = await self._request("list.json", {
            "corp_code": corp_code,
            "bgn_de": start_date,
            "end_de": end_date,
            "page_count": "30",
        })

        filings: list[DartFiling] = []
        for item in raw.get("list", []):
            filings.append(DartFiling(
                corp_code=item.get("corp_code", ""),
                corp_name=item.get("corp_name", ""),
                rcept_no=item.get("rcept_no", ""),
                report_nm=item.get("report_nm", ""),
                rcept_dt=item.get("rcept_dt", ""),
                flr_nm=item.get("flr_nm", ""),
                rm=item.get("rm", ""),
            ))

        return DartFilingList(
            total_count=int(raw.get("total_count", len(filings))),
            filings=filings,
        )


def _parse_amount(val: Any) -> int | None:
    """DART 금액 문자열 → int. 빈값/비수치는 None."""
    if val is None or val == "":
        return None
    try:
        return int(str(val).replace(",", ""))
    except (ValueError, TypeError):
        return None
