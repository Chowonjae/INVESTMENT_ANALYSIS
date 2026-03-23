"""Company resolver tests."""

import pytest
from app.services.company_resolver import CompanyResolver
from app.schemas.common import ShareType


class TestCompanyResolver:
    def setup_method(self):
        self.resolver = CompanyResolver()

    def test_resolve_by_name(self):
        result = self.resolver.resolve("삼성전자")
        assert result is not None
        assert result.stock_code == "005930"
        assert result.company_name == "삼성전자"

    def test_resolve_by_code(self):
        result = self.resolver.resolve("005930")
        assert result is not None
        assert result.company_name == "삼성전자"

    def test_resolve_by_alias(self):
        result = self.resolver.resolve("삼전")
        assert result is not None
        assert result.stock_code == "005930"

    def test_resolve_by_english(self):
        result = self.resolver.resolve("Samsung Electronics")
        assert result is not None
        assert result.stock_code == "005930"

    def test_resolve_case_insensitive(self):
        result = self.resolver.resolve("samsung electronics")
        assert result is not None

    def test_resolve_preferred_share(self):
        result = self.resolver.resolve("삼성전자우")
        assert result is not None
        assert result.stock_code == "005935"
        assert result.share_type == ShareType.PREFERRED

    def test_resolve_unknown(self):
        result = self.resolver.resolve("존재하지않는회사")
        assert result is None

    def test_resolve_or_raise(self):
        with pytest.raises(ValueError, match="기업을 식별할 수 없습니다"):
            self.resolver.resolve_or_raise("존재하지않는회사")

    def test_get_search_terms(self):
        company = self.resolver.resolve("현대차")
        assert company is not None
        terms = self.resolver.get_search_terms(company)
        assert "현대자동차" in terms
        assert "Hyundai Motor" in terms

    def test_multiple_companies(self):
        """여러 기업이 정상적으로 구분되는지."""
        samsung = self.resolver.resolve("삼성전자")
        sk = self.resolver.resolve("SK하이닉스")
        assert samsung is not None and sk is not None
        assert samsung.stock_code != sk.stock_code
