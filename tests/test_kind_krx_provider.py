"""KIND/KRX provider tests."""

import pytest

from app.providers.kind_krx import KindKrxProvider


class TestKindKrxNormalize:
    def test_normalize_normal(self):
        provider = KindKrxProvider()
        result = provider.normalize({
            "stock_code": "005930",
            "is_managed": False,
            "is_caution": False,
            "managed_reason": "",
            "caution_reason": "",
        })
        assert result.stock_code == "005930"
        assert result.is_managed is False
        assert result.is_caution is False
        assert result.listing_status == "정상"
        assert result.has_risk is False

    def test_normalize_managed(self):
        provider = KindKrxProvider()
        result = provider.normalize({
            "stock_code": "123456",
            "is_managed": True,
            "is_caution": False,
            "managed_reason": "감사의견 거절",
            "caution_reason": "",
        })
        assert result.is_managed is True
        assert result.listing_status == "관리종목"
        assert result.managed_reason == "감사의견 거절"
        assert result.has_risk is True

    def test_normalize_caution(self):
        provider = KindKrxProvider()
        result = provider.normalize({
            "stock_code": "654321",
            "is_managed": False,
            "is_caution": True,
            "managed_reason": "",
            "caution_reason": "주가 급변",
        })
        assert result.is_caution is True
        assert result.has_risk is True
