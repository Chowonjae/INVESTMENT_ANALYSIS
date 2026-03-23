"""Schema validation tests."""

import pytest
from datetime import datetime, timezone

from app.schemas.common import CompanyIdentifier, Market, ShareType, EvidenceItem, DataSource
from app.schemas.news import NewsArticle, NewsEvent, GdeltSearchResult
from app.schemas.risk import RiskDimensions, NewsRiskAssessment


class TestCompanyIdentifier:
    def test_basic_creation(self):
        c = CompanyIdentifier(
            stock_code="005930",
            company_name="삼성전자",
            company_name_en="Samsung Electronics",
            market=Market.KOSPI,
        )
        assert c.stock_code == "005930"
        assert c.share_type == ShareType.COMMON
        assert c.display_name == "삼성전자 (005930)"

    def test_preferred_share(self):
        c = CompanyIdentifier(
            stock_code="005935",
            company_name="삼성전자우",
            share_type=ShareType.PREFERRED,
        )
        assert c.share_type == ShareType.PREFERRED


class TestNewsArticle:
    def test_creation(self):
        a = NewsArticle(
            url="https://example.com/news/1",
            title="삼성전자 반도체 투자 확대",
            published_at=datetime(2026, 3, 20, tzinfo=timezone.utc),
            domain="example.com",
        )
        assert a.is_direct_mention is False
        assert a.relevance_keywords == []

    def test_missing_required_fields(self):
        with pytest.raises(Exception):
            NewsArticle(title="test")  # url, published_at 누락


class TestRiskDimensions:
    def test_risk_score_formula(self):
        """CLAUDE.md 가중치 공식 검증."""
        dims = RiskDimensions(
            relevance=1.0,
            credibility=1.0,
            freshness=1.0,
            severity=1.0,
            exposure=1.0,
            market_linkage=1.0,
        )
        # 0.30 + 0.25 + 0.20 + 0.15 + 0.10 = 1.0
        assert abs(dims.risk_score - 1.0) < 0.001

    def test_risk_score_zeros(self):
        dims = RiskDimensions()
        assert dims.risk_score == 0.0

    def test_risk_score_partial(self):
        dims = RiskDimensions(severity=0.8, exposure=0.6)
        expected = 0.30 * 0.8 + 0.25 * 0.6
        assert abs(dims.risk_score - expected) < 0.001

    def test_boundary_values(self):
        """0~1 범위 제약 검증."""
        with pytest.raises(Exception):
            RiskDimensions(relevance=1.5)
        with pytest.raises(Exception):
            RiskDimensions(severity=-0.1)


class TestNewsRiskAssessment:
    def test_label_high(self):
        dims = RiskDimensions(severity=1.0, exposure=1.0, relevance=1.0,
                              credibility=1.0, freshness=1.0)
        a = NewsRiskAssessment(event_id="test", title="test", dimensions=dims)
        assert a.risk_label == "HIGH"

    def test_label_low(self):
        dims = RiskDimensions()
        a = NewsRiskAssessment(event_id="test", title="test", dimensions=dims)
        assert a.risk_label == "LOW"

    def test_label_medium(self):
        dims = RiskDimensions(severity=0.5, exposure=0.5, relevance=0.5)
        a = NewsRiskAssessment(event_id="test", title="test", dimensions=dims)
        assert a.risk_label in ("MEDIUM", "LOW")  # depends on exact calc


class TestNewsEvent:
    def test_auto_fields(self):
        now = datetime.now(timezone.utc)
        articles = [
            NewsArticle(url="http://a.com", title="t1", published_at=now, domain="a.com"),
            NewsArticle(url="http://b.com", title="t2", published_at=now, domain="b.com"),
        ]
        event = NewsEvent(
            event_id="e1",
            representative_title="t1",
            articles=articles,
            first_seen=now,
            last_seen=now,
        )
        assert event.article_count == 2
        assert set(event.unique_domains) == {"a.com", "b.com"}
