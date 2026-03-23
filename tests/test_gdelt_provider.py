"""GDELT provider adapter tests with mock responses."""

import pytest
from datetime import datetime, timezone

from app.providers.gdelt import GdeltProvider, _parse_gdelt_date
from app.schemas.common import CompanyIdentifier, Market, ProviderQuery

# 모의 GDELT 응답
MOCK_GDELT_RESPONSE = {
    "articles": [
        {
            "url": "https://news.example.com/samsung-1",
            "url_mobile": "",
            "title": "삼성전자, 반도체 투자 10조원 확대 발표",
            "seendate": "20260320T090000Z",
            "socialimage": "",
            "domain": "news.example.com",
            "language": "Korean",
            "sourcecountry": "South Korea",
        },
        {
            "url": "https://reuters.com/samsung-chips",
            "url_mobile": "",
            "title": "Samsung Electronics to boost chip investment",
            "seendate": "20260320T100000Z",
            "socialimage": "",
            "domain": "reuters.com",
            "language": "English",
            "sourcecountry": "United States",
        },
        {
            "url": "",  # URL 없는 기사 → 필터링됨
            "title": "Bad article",
            "seendate": "20260320T110000Z",
            "domain": "bad.com",
            "language": "English",
            "sourcecountry": "",
        },
        {
            "url": "https://news.example.com/samsung-1",  # 중복 URL
            "title": "삼성전자, 반도체 투자 10조원 확대 발표",
            "seendate": "20260320T090000Z",
            "domain": "news.example.com",
            "language": "Korean",
            "sourcecountry": "South Korea",
        },
    ]
}

MOCK_EMPTY_RESPONSE: dict = {"articles": []}

SAMSUNG = CompanyIdentifier(
    stock_code="005930",
    company_name="삼성전자",
    company_name_en="Samsung Electronics",
    market=Market.KOSPI,
)


class TestGdeltDateParsing:
    def test_valid_date(self):
        dt = _parse_gdelt_date("20260320T090000Z")
        assert dt is not None
        assert dt.year == 2026
        assert dt.month == 3
        assert dt.day == 20
        assert dt.hour == 9
        assert dt.tzinfo == timezone.utc

    def test_empty_date(self):
        assert _parse_gdelt_date("") is None

    def test_invalid_date(self):
        assert _parse_gdelt_date("not-a-date") is None


class TestGdeltNormalize:
    def setup_method(self):
        self.provider = GdeltProvider()

    def test_normalize_valid_articles(self):
        result = self.provider.normalize(MOCK_GDELT_RESPONSE)
        # URL 없는 기사 제외, 중복은 normalize 단계에서는 유지
        assert result.total_articles == 3  # 2 valid + 1 duplicate
        assert all(a.url for a in result.articles)

    def test_normalize_empty(self):
        result = self.provider.normalize(MOCK_EMPTY_RESPONSE)
        assert result.total_articles == 0
        assert result.articles == []

    def test_article_fields(self):
        result = self.provider.normalize(MOCK_GDELT_RESPONSE)
        first = result.articles[0]
        assert "삼성전자" in first.title
        assert first.domain == "news.example.com"
        assert first.language == "Korean"


class TestGdeltQueryBuild:
    def setup_method(self):
        self.provider = GdeltProvider()

    def test_query_string_includes_names(self):
        query = ProviderQuery(company=SAMSUNG)
        q = self.provider._build_query_string(query)
        assert "삼성전자" in q
        assert "Samsung Electronics" in q

    def test_query_with_keywords(self):
        query = ProviderQuery(company=SAMSUNG, keywords=["반도체", "투자"])
        q = self.provider._build_query_string(query)
        assert "반도체" in q
        assert "투자" in q

    def test_params_format(self):
        query = ProviderQuery(company=SAMSUNG, timespan="30d", max_records=100)
        params = self.provider._build_params(query)
        assert params["mode"] == "ArtList"
        assert params["format"] == "json"
        assert params["maxrecords"] == "100"
        assert params["timespan"] == "30d"
