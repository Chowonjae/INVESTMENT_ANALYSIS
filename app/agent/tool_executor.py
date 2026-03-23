"""Tool executor: dispatches tool calls to actual providers.

Claude가 tool_use로 요청한 도구를 실행하고 JSON 결과를 반환한다.
"""

import json
import logging
import time
from typing import Any

from app.providers.dart import DartProvider
from app.providers.ecos import EcosProvider
from app.providers.gdelt import GdeltProvider
from app.providers.kind_krx import KindKrxProvider
from app.providers.kis import KisProvider
from app.schemas.common import CompanyIdentifier, ProviderQuery
from app.services.company_resolver import CompanyResolver
from app.services.country_exposure import get_exposure
from app.services.news_analyzer import NewsAnalyzer

logger = logging.getLogger(__name__)


class ToolExecutor:
    """Agent tool 호출 디스패처."""

    def __init__(self, default_timespan: str = "7d") -> None:
        self._resolver = CompanyResolver()
        self._kis = KisProvider()
        self._dart = DartProvider()
        self._kind_krx = KindKrxProvider()
        self._ecos = EcosProvider()
        self._gdelt = GdeltProvider()
        self._news_analyzer = NewsAnalyzer()
        self._default_timespan = default_timespan

    async def execute(self, tool_name: str, tool_input: dict[str, Any]) -> str:
        """도구 이름과 입력을 받아 실행, JSON 문자열 반환."""
        # 입력 요약 (긴 값 잘라서 표시)
        input_preview = {
            k: (v[:60] + "..." if isinstance(v, str) and len(v) > 60 else v)
            for k, v in tool_input.items()
        }
        logger.info("Tool call: %s input=%s", tool_name, input_preview)
        t0 = time.perf_counter()

        try:
            handler = getattr(self, f"_handle_{tool_name}", None)
            if handler is None:
                logger.warning("Unknown tool requested: %s", tool_name)
                return json.dumps({"error": f"Unknown tool: {tool_name}"}, ensure_ascii=False)
            result = await handler(tool_input)
            elapsed_ms = (time.perf_counter() - t0) * 1000
            logger.info(
                "Tool done: %s elapsed=%.0fms result_len=%d",
                tool_name, elapsed_ms, len(result),
            )
            return result
        except Exception as e:
            elapsed_ms = (time.perf_counter() - t0) * 1000
            logger.error(
                "Tool failed: %s elapsed=%.0fms error=%s",
                tool_name, elapsed_ms, e, exc_info=True,
            )
            return json.dumps(
                {"error": str(e), "tool": tool_name},
                ensure_ascii=False,
            )

    async def _handle_resolve_company(self, input: dict) -> str:
        query = input.get("query", "")
        logger.debug("resolve_company: query=%r", query)
        company = self._resolver.resolve(query)
        if company is None:
            logger.warning("Company not resolved: query=%r", query)
            return json.dumps(
                {"error": f"기업을 식별할 수 없습니다: '{query}'", "suggestion": "정확한 회사명이나 6자리 종목코드를 사용해 주세요."},
                ensure_ascii=False,
            )
        logger.info(
            "Company resolved: query=%r -> %s (%s)",
            query, company.company_name, company.stock_code,
        )
        return company.model_dump_json()

    async def _handle_get_stock_price(self, input: dict) -> str:
        stock_code = input.get("stock_code", "")
        include_history = input.get("include_history", False)
        logger.debug("get_stock_price: stock_code=%s include_history=%s", stock_code, include_history)

        try:
            price = await self._kis.get_current_price(stock_code)
            result: dict[str, Any] = price.model_dump(mode="json")

            if include_history:
                history = await self._kis.get_daily_prices(stock_code)
                result["price_history"] = history.model_dump(mode="json")

            logger.info(
                "Stock price fetched: %s current=%s change_rate=%s",
                stock_code,
                result.get("current_price"),
                result.get("change_rate"),
            )
            return json.dumps(result, ensure_ascii=False, default=str)
        except ValueError as e:
            logger.warning("get_stock_price failed (config): %s", e)
            return json.dumps({"error": str(e), "hint": "KIS_APP_KEY, KIS_APP_SECRET이 .env에 설정되어야 합니다."}, ensure_ascii=False)

    async def _handle_get_financials(self, input: dict) -> str:
        stock_code = input.get("stock_code", "")
        fiscal_year = input.get("fiscal_year", "")
        report_type = input.get("report_type", "annual")
        consolidated = input.get("consolidated", True)
        logger.debug(
            "get_financials: stock_code=%s fiscal_year=%s report_type=%s consolidated=%s",
            stock_code, fiscal_year, report_type, consolidated,
        )

        try:
            report = await self._dart.get_financials(stock_code, fiscal_year, report_type, consolidated)
            logger.info(
                "Financials fetched: %s year=%s items=%d",
                stock_code, fiscal_year or "latest",
                len(report.statements) if hasattr(report, "statements") else 0,
            )
            return report.model_dump_json()
        except ValueError as e:
            logger.warning("get_financials failed (config): %s", e)
            return json.dumps({"error": str(e), "hint": "DART_API_KEY가 .env에 설정되어야 합니다."}, ensure_ascii=False)

    async def _handle_search_filings(self, input: dict) -> str:
        stock_code = input.get("stock_code", "")
        days_back = input.get("days_back", 90)
        logger.debug("search_filings: stock_code=%s days_back=%d", stock_code, days_back)

        try:
            filings = await self._dart.search_filings(stock_code, days_back)
            filing_count = len(filings.filings) if hasattr(filings, "filings") else 0
            logger.info("Filings fetched: %s count=%d", stock_code, filing_count)
            return filings.model_dump_json()
        except ValueError as e:
            logger.warning("search_filings failed (config): %s", e)
            return json.dumps({"error": str(e)}, ensure_ascii=False)

    async def _handle_search_news(self, input: dict) -> str:
        company_name = input.get("company_name", "")
        company_name_en = input.get("company_name_en", "")
        keywords = input.get("keywords", [])
        timespan = input.get("timespan", self._default_timespan)
        logger.debug(
            "search_news: company=%r keywords=%s timespan=%s",
            company_name, keywords, timespan,
        )

        company = CompanyIdentifier(
            stock_code="000000",
            company_name=company_name,
            company_name_en=company_name_en or "",
        )

        # 기업명으로 resolve 시도하여 더 정확한 정보 얻기
        resolved = self._resolver.resolve(company_name)
        if resolved:
            company = resolved

        query = ProviderQuery(
            company=company,
            keywords=keywords,
            timespan=timespan,
        )

        result = await self._gdelt.search_and_normalize(query)
        result = self._news_analyzer.analyze(result, company)
        risk_summary = self._news_analyzer.score_risks(result, company)

        logger.info(
            "News searched: company=%r total_articles=%d events=%d overall_risk=%s",
            company_name, result.total_articles, len(result.events),
            risk_summary.overall_risk_label,
        )

        # 요약 구성
        output = {
            "total_articles": result.total_articles,
            "total_events": len(result.events),
            "risk_summary": {
                "overall_risk_label": risk_summary.overall_risk_label,
                "avg_risk_score": risk_summary.avg_risk_score,
                "high_risk_count": risk_summary.high_risk_count,
                "medium_risk_count": risk_summary.medium_risk_count,
                "low_risk_count": risk_summary.low_risk_count,
            },
            "top_events": [
                {
                    "title": e.representative_title,
                    "article_count": e.article_count,
                    "unique_domains": e.unique_domains,
                    "first_seen": e.first_seen.isoformat(),
                    "has_direct_mention": any(a.is_direct_mention for a in e.articles),
                }
                for e in result.events[:10]
            ],
            "top_risks": [
                {
                    "title": r.title,
                    "risk_score": r.risk_score,
                    "risk_label": r.risk_label,
                    "dimensions": r.dimensions.model_dump(),
                }
                for r in risk_summary.top_risks[:5]
            ],
        }
        return json.dumps(output, ensure_ascii=False, default=str)

    async def _handle_check_trading_status(self, input: dict) -> str:
        stock_code = input.get("stock_code", "")
        company_name = input.get("company_name", "")
        logger.debug("check_trading_status: stock_code=%s company=%r", stock_code, company_name)

        try:
            status = await self._kind_krx.check_status(stock_code, company_name)
            logger.info(
                "Trading status: %s has_risk=%s status=%s",
                stock_code, status.has_risk, status.status,
            )
            return status.model_dump_json()
        except Exception as e:
            logger.warning("check_trading_status failed: %s", e)
            # graceful degradation
            return json.dumps({
                "stock_code": stock_code,
                "status": "확인 불가",
                "error": str(e),
                "note": "KIND/KRX 조회에 실패했습니다. 거래소 사이트에서 직접 확인해 주세요.",
            }, ensure_ascii=False)

    async def _handle_get_macro_indicators(self, input: dict) -> str:
        logger.debug("get_macro_indicators called")
        try:
            snapshot = await self._ecos.get_macro_snapshot()
            logger.info(
                "Macro snapshot: base_rate=%s usd_krw=%s",
                getattr(snapshot, "base_rate", "N/A"),
                getattr(snapshot, "usd_krw", "N/A"),
            )
            return snapshot.model_dump_json()
        except ValueError as e:
            logger.warning("get_macro_indicators failed (config): %s", e)
            return json.dumps({"error": str(e), "hint": "ECOS_API_KEY가 .env에 설정되어야 합니다."}, ensure_ascii=False)

    async def _handle_get_country_exposure(self, input: dict) -> str:
        stock_code = input.get("stock_code", "")
        logger.debug("get_country_exposure: stock_code=%s", stock_code)
        exposure = get_exposure(stock_code)
        if exposure is None:
            logger.info("Country exposure not available: stock_code=%s", stock_code)
            return json.dumps({
                "stock_code": stock_code,
                "available": False,
                "note": "해당 기업의 국가별 노출도 데이터가 없습니다. 향후 DART 재무제표에서 자동 추출 예정.",
            }, ensure_ascii=False)
        result = exposure.model_dump()
        result["stock_code"] = stock_code
        result["available"] = True
        country_count = len(result.get("revenue_by_country", {}))
        logger.info(
            "Country exposure fetched: stock_code=%s countries=%d",
            stock_code, country_count,
        )
        return json.dumps(result, ensure_ascii=False)
