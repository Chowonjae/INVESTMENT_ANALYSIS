"""KIS provider tests with mock responses."""

import pytest
from unittest.mock import AsyncMock, patch, PropertyMock
from datetime import datetime, timezone

from app.providers.kis import KisProvider, _safe_int, _safe_float

MOCK_PRICE_RESPONSE = {
    "output": {
        "stck_shrn_iscd": "005930",
        "stck_prpr": "72000",
        "prdy_vrss": "-1000",
        "prdy_ctrt": "-1.37",
        "acml_vol": "12345678",
        "acml_tr_pbmn": "890000000000",
        "hts_avls": "4300000",
        "stck_hgpr": "73000",
        "stck_lwpr": "71500",
        "stck_oprc": "72500",
        "stck_sdpr": "73000",
    },
    "rt_cd": "0",
    "msg_cd": "MCA00000",
}

MOCK_DAILY_RESPONSE = {
    "output": [
        {
            "stck_bsop_date": "20260320",
            "stck_oprc": "72000",
            "stck_hgpr": "73000",
            "stck_lwpr": "71000",
            "stck_clpr": "72500",
            "acml_vol": "10000000",
            "prdy_ctrt": "0.50",
        },
        {
            "stck_bsop_date": "20260319",
            "stck_oprc": "71000",
            "stck_hgpr": "72000",
            "stck_lwpr": "70500",
            "stck_clpr": "72000",
            "acml_vol": "9000000",
            "prdy_ctrt": "-0.30",
        },
    ]
}


class TestSafeConversions:
    def test_safe_int(self):
        assert _safe_int("72000") == 72000
        assert _safe_int("1,234,567") == 1234567
        assert _safe_int("") == 0
        assert _safe_int("abc") == 0

    def test_safe_float(self):
        assert _safe_float("-1.37") == -1.37
        assert _safe_float("") == 0.0


class TestKisNormalize:
    def test_normalize_price(self):
        provider = KisProvider()
        result = provider.normalize(MOCK_PRICE_RESPONSE)
        assert result.price == 72000
        assert result.change == -1000
        assert result.change_pct == -1.37
        assert result.volume == 12345678
        assert result.high == 73000
        assert result.low == 71500

    def test_normalize_empty(self):
        provider = KisProvider()
        result = provider.normalize({"output": {}})
        assert result.price == 0


class TestKisDailyNormalize:
    def test_normalize_daily(self):
        result = KisProvider._normalize_daily("005930", MOCK_DAILY_RESPONSE)
        assert len(result.prices) == 2
        assert result.prices[0].close == 72500
        assert result.prices[1].close == 72000
        assert result.stock_code == "005930"

    def test_normalize_empty_daily(self):
        result = KisProvider._normalize_daily("005930", {"output": []})
        assert len(result.prices) == 0


class TestKisConfigCheck:
    def test_unconfigured_raises(self):
        with patch("app.providers.kis.settings") as mock_settings:
            mock_settings.kis_app_key = ""
            mock_settings.kis_app_secret = ""
            mock_settings.kis_base_url = "https://openapi.koreainvestment.com:9443"
            provider = KisProvider()
            with pytest.raises(ValueError, match="KIS API key not configured"):
                provider._check_configured()
