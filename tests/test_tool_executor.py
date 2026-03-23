"""Tool executor tests with mocked providers."""

import json
import pytest
from unittest.mock import AsyncMock, patch, MagicMock, PropertyMock

from app.agent.tool_executor import ToolExecutor


class TestResolveCompany:
    @pytest.mark.asyncio
    async def test_resolve_known(self):
        executor = ToolExecutor()
        result = await executor.execute("resolve_company", {"query": "삼성전자"})
        data = json.loads(result)
        assert data["stock_code"] == "005930"
        assert data["company_name"] == "삼성전자"

    @pytest.mark.asyncio
    async def test_resolve_by_alias(self):
        executor = ToolExecutor()
        result = await executor.execute("resolve_company", {"query": "삼전"})
        data = json.loads(result)
        assert data["stock_code"] == "005930"

    @pytest.mark.asyncio
    async def test_resolve_unknown(self):
        executor = ToolExecutor()
        result = await executor.execute("resolve_company", {"query": "없는회사"})
        data = json.loads(result)
        assert "error" in data

    @pytest.mark.asyncio
    async def test_resolve_english(self):
        executor = ToolExecutor()
        result = await executor.execute("resolve_company", {"query": "Samsung Electronics"})
        data = json.loads(result)
        assert data["stock_code"] == "005930"


class TestUnknownTool:
    @pytest.mark.asyncio
    async def test_unknown_tool(self):
        executor = ToolExecutor()
        result = await executor.execute("nonexistent_tool", {})
        data = json.loads(result)
        assert "error" in data
        assert "Unknown tool" in data["error"]


class TestGetCountryExposure:
    @pytest.mark.asyncio
    async def test_known_company(self):
        executor = ToolExecutor()
        result = await executor.execute("get_country_exposure", {"stock_code": "005930"})
        data = json.loads(result)
        assert data["available"] is True
        assert "US" in data["revenue_countries"]

    @pytest.mark.asyncio
    async def test_unknown_company(self):
        executor = ToolExecutor()
        result = await executor.execute("get_country_exposure", {"stock_code": "999999"})
        data = json.loads(result)
        assert data["available"] is False


class TestSearchNews:
    @pytest.mark.asyncio
    async def test_search_news_mock(self):
        executor = ToolExecutor()

        mock_result_data = {"articles": []}
        with patch.object(executor._gdelt, "_fetch", new_callable=AsyncMock) as mock_fetch:
            mock_fetch.return_value = mock_result_data
            result = await executor.execute("search_news", {
                "company_name": "삼성전자",
                "timespan": "7d",
            })
            data = json.loads(result)
            assert "total_articles" in data
            assert "risk_summary" in data


class TestGetStockPrice:
    @pytest.mark.asyncio
    async def test_unconfigured(self):
        with patch("app.providers.kis.settings") as mock_settings:
            mock_settings.kis_app_key = ""
            mock_settings.kis_app_secret = ""
            mock_settings.kis_base_url = "https://openapi.koreainvestment.com:9443"
            executor = ToolExecutor()
            result = await executor.execute("get_stock_price", {"stock_code": "005930"})
        data = json.loads(result)
        assert "error" in data
        assert "KIS" in data.get("hint", "") or "KIS" in data.get("error", "")


class TestGetFinancials:
    @pytest.mark.asyncio
    async def test_unconfigured(self):
        """DART API 키 미설정 시 에러 반환 (설정값 격리)."""
        with patch("app.providers.dart.settings") as mock_settings:
            mock_settings.dart_api_key = ""
            mock_settings.dart_base_url = "https://opendart.fss.or.kr/api"
            executor = ToolExecutor()
            result = await executor.execute("get_financials", {"stock_code": "005930"})
        data = json.loads(result)
        assert "error" in data


class TestGetMacroIndicators:
    @pytest.mark.asyncio
    async def test_unconfigured(self):
        """ECOS API 키 미설정 시 에러 반환 (설정값 격리)."""
        with patch("app.providers.ecos.settings") as mock_settings:
            mock_settings.ecos_api_key = ""
            mock_settings.ecos_base_url = "https://ecos.bok.or.kr/api"
            executor = ToolExecutor()
            result = await executor.execute("get_macro_indicators", {})
        data = json.loads(result)
        assert "error" in data
