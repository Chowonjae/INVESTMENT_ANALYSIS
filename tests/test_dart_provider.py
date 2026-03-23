"""DART provider tests with mock responses."""

import pytest
from unittest.mock import AsyncMock, patch

from app.providers.dart import DartProvider, _parse_amount

MOCK_FINANCIAL_RESPONSE = {
    "status": "000",
    "message": "정상",
    "list": [
        {
            "rcept_no": "20260401000001",
            "reprt_code": "11011",
            "bsns_year": "2025",
            "corp_code": "00126380",
            "stock_code": "005930",
            "corp_name": "삼성전자",
            "fs_div": "CFS",
            "sj_div": "BS",
            "account_nm": "자산총계",
            "thstrm_amount": "450,000,000,000,000",
            "frmtrm_amount": "420,000,000,000,000",
        },
        {
            "rcept_no": "20260401000001",
            "reprt_code": "11011",
            "bsns_year": "2025",
            "corp_code": "00126380",
            "stock_code": "005930",
            "corp_name": "삼성전자",
            "fs_div": "CFS",
            "sj_div": "IS",
            "account_nm": "매출액",
            "thstrm_amount": "280,000,000,000,000",
            "frmtrm_amount": "260,000,000,000,000",
        },
    ]
}

MOCK_FILING_RESPONSE = {
    "status": "000",
    "total_count": "2",
    "list": [
        {
            "corp_code": "00126380",
            "corp_name": "삼성전자",
            "rcept_no": "20260315000001",
            "report_nm": "사업보고서 (2025.12)",
            "rcept_dt": "20260315",
            "flr_nm": "삼성전자",
            "rm": "",
        },
        {
            "corp_code": "00126380",
            "corp_name": "삼성전자",
            "rcept_no": "20260220000001",
            "report_nm": "주요사항보고서(유상증자결정)",
            "rcept_dt": "20260220",
            "flr_nm": "삼성전자",
            "rm": "유",
        },
    ]
}


class TestParseAmount:
    def test_normal(self):
        assert _parse_amount("280,000,000,000,000") == 280000000000000

    def test_negative(self):
        assert _parse_amount("-1,000,000") == -1000000

    def test_none(self):
        assert _parse_amount(None) is None

    def test_empty(self):
        assert _parse_amount("") is None

    def test_non_numeric(self):
        assert _parse_amount("N/A") is None


class TestDartNormalize:
    def test_normalize_financials(self):
        provider = DartProvider()
        result = provider.normalize(MOCK_FINANCIAL_RESPONSE)
        assert result.company_name == "삼성전자"
        assert result.fiscal_year == "2025"
        assert result.consolidated is True
        assert len(result.statements) == 2
        assert result.statements[0].account_name == "자산총계"
        assert result.statements[0].current_amount == 450000000000000
        assert result.statements[1].account_name == "매출액"

    def test_normalize_empty(self):
        provider = DartProvider()
        result = provider.normalize({"list": []})
        assert len(result.statements) == 0


class TestDartConfigCheck:
    def test_unconfigured_raises(self):
        """API 키 미설정 시 ValueError 발생 (설정값 격리).

        _api_key는 __init__에서 settings에서 복사되므로, provider 생성을 patch 안에서 수행.
        """
        with patch("app.providers.dart.settings") as mock_settings:
            mock_settings.dart_api_key = ""
            mock_settings.dart_base_url = "https://opendart.fss.or.kr/api"
            provider = DartProvider()
            with pytest.raises(ValueError, match="DART API key not configured"):
                provider._check_configured()
