"""ECOS provider tests."""

import pytest
from unittest.mock import patch

from app.providers.ecos import EcosProvider, _safe_float


MOCK_ECOS_RESPONSE = {
    "base_rate": [
        {
            "STAT_CODE": "722Y001",
            "STAT_NAME": "한국은행 기준금리",
            "ITEM_CODE1": "0101000",
            "ITEM_NAME1": "한국은행 기준금리",
            "TIME": "20260320",
            "DATA_VALUE": "3.00",
            "UNIT_NAME": "%",
        }
    ],
    "usd_krw": [
        {
            "STAT_CODE": "731Y003",
            "STAT_NAME": "원/달러 환율",
            "ITEM_CODE1": "0000001",
            "ITEM_NAME1": "원/미국달러(매매기준율)",
            "TIME": "20260320",
            "DATA_VALUE": "1,350.50",
            "UNIT_NAME": "원",
        }
    ],
    "cpi_yoy": [
        {
            "STAT_CODE": "901Y009",
            "STAT_NAME": "소비자물가지수",
            "ITEM_CODE1": "0",
            "ITEM_NAME1": "총지수",
            "TIME": "202602",
            "DATA_VALUE": "2.1",
            "UNIT_NAME": "%",
        }
    ],
}


class TestSafeFloat:
    def test_normal(self):
        assert _safe_float("3.00") == 3.0

    def test_with_comma(self):
        assert _safe_float("1,350.50") == 1350.5

    def test_none(self):
        assert _safe_float(None) is None

    def test_empty(self):
        assert _safe_float("") is None


class TestEcosNormalize:
    def test_normalize(self):
        provider = EcosProvider()
        result = provider.normalize(MOCK_ECOS_RESPONSE)
        assert len(result.indicators) == 3
        assert result.indicators[0].stat_name == "한국은행 기준금리"
        assert result.indicators[0].value == 3.0
        assert result.indicators[1].value == 1350.5

    def test_normalize_empty(self):
        provider = EcosProvider()
        result = provider.normalize({})
        assert len(result.indicators) == 0


class TestEcosConfigCheck:
    def test_unconfigured_raises(self):
        """API 키 미설정 시 ValueError 발생 (설정값 격리).

        _api_key는 __init__에서 settings에서 복사되므로, provider 생성을 patch 안에서 수행.
        """
        with patch("app.providers.ecos.settings") as mock_settings:
            mock_settings.ecos_api_key = ""
            mock_settings.ecos_base_url = "https://ecos.bok.or.kr/api"
            provider = EcosProvider()
            with pytest.raises(ValueError, match="ECOS API key not configured"):
                provider._check_configured()
