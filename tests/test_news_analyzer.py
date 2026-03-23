"""News analyzer tests: dedup, event grouping, scoring."""

import pytest
from datetime import datetime, timezone, timedelta

from app.schemas.common import CompanyIdentifier, Market
from app.schemas.news import GdeltSearchResult, NewsArticle
from app.services.news_analyzer import NewsAnalyzer

SAMSUNG = CompanyIdentifier(
    stock_code="005930",
    company_name="삼성전자",
    company_name_en="Samsung Electronics",
    market=Market.KOSPI,
)

NOW = datetime.now(timezone.utc)


def _make_article(
    url: str = "https://example.com/1",
    title: str = "삼성전자 뉴스",
    domain: str = "example.com",
    hours_ago: int = 0,
) -> NewsArticle:
    return NewsArticle(
        url=url,
        title=title,
        published_at=NOW - timedelta(hours=hours_ago),
        domain=domain,
    )


class TestDedupByUrl:
    def test_removes_exact_duplicates(self):
        analyzer = NewsAnalyzer()
        articles = [
            _make_article(url="https://a.com/1"),
            _make_article(url="https://a.com/1"),
            _make_article(url="https://b.com/2"),
        ]
        result = analyzer._dedup_by_url(articles)
        assert len(result) == 2

    def test_ignores_query_string(self):
        analyzer = NewsAnalyzer()
        articles = [
            _make_article(url="https://a.com/1?ref=twitter"),
            _make_article(url="https://a.com/1?ref=facebook"),
        ]
        result = analyzer._dedup_by_url(articles)
        assert len(result) == 1

    def test_preserves_unique(self):
        analyzer = NewsAnalyzer()
        articles = [
            _make_article(url="https://a.com/1"),
            _make_article(url="https://b.com/2"),
            _make_article(url="https://c.com/3"),
        ]
        result = analyzer._dedup_by_url(articles)
        assert len(result) == 3


class TestEventGrouping:
    def test_similar_titles_grouped(self):
        analyzer = NewsAnalyzer()
        articles = [
            _make_article(url="https://a.com/1", title="삼성전자 반도체 투자 확대 발표"),
            _make_article(url="https://b.com/2", title="삼성전자 반도체 투자 확대 공식 발표"),
            _make_article(url="https://c.com/3", title="현대차 신차 출시 계획"),
        ]
        result = GdeltSearchResult(
            query_terms=["삼성전자"], timespan="7d",
            total_articles=3, articles=articles,
        )
        analyzed = analyzer.analyze(result, SAMSUNG)
        # 삼성 2건은 같은 이벤트, 현대차 1건은 별도
        assert len(analyzed.events) == 2

    def test_different_time_window_separate(self):
        analyzer = NewsAnalyzer()
        articles = [
            _make_article(url="https://a.com/1", title="삼성전자 실적 발표", hours_ago=0),
            _make_article(url="https://b.com/2", title="삼성전자 실적 발표", hours_ago=72),
        ]
        result = GdeltSearchResult(
            query_terms=["삼성전자"], timespan="7d",
            total_articles=2, articles=articles,
        )
        analyzed = analyzer.analyze(result, SAMSUNG)
        # 72시간 차이 → 별도 이벤트 (48시간 창)
        assert len(analyzed.events) == 2

    def test_empty_articles(self):
        analyzer = NewsAnalyzer()
        result = GdeltSearchResult(
            query_terms=["삼성전자"], timespan="7d",
            total_articles=0, articles=[],
        )
        analyzed = analyzer.analyze(result, SAMSUNG)
        assert len(analyzed.events) == 0


class TestRelevanceTagging:
    def test_direct_mention(self):
        analyzer = NewsAnalyzer()
        articles = [
            _make_article(title="삼성전자 반도체 라인 증설"),
            _make_article(title="반도체 업황 개선 전망"),
        ]
        tagged = analyzer._tag_relevance(articles, SAMSUNG)
        assert tagged[0].is_direct_mention is True
        assert tagged[1].is_direct_mention is False

    def test_english_mention(self):
        analyzer = NewsAnalyzer()
        articles = [_make_article(title="Samsung Electronics chip expansion")]
        tagged = analyzer._tag_relevance(articles, SAMSUNG)
        assert tagged[0].is_direct_mention is True


class TestRiskScoring:
    def test_scoring_produces_valid_scores(self):
        analyzer = NewsAnalyzer()
        articles = [
            _make_article(url="https://reuters.com/1",
                         title="삼성전자 소송 위험",
                         domain="reuters.com"),
        ]
        result = GdeltSearchResult(
            query_terms=["삼성전자"], timespan="7d",
            total_articles=1, articles=articles,
        )
        analyzed = analyzer.analyze(result, SAMSUNG)
        risk_summary = analyzer.score_risks(analyzed, SAMSUNG)

        assert risk_summary.total_events >= 1
        assert 0.0 <= risk_summary.avg_risk_score <= 1.0
        assert risk_summary.overall_risk_label in ("HIGH", "MEDIUM", "LOW")

    def test_high_severity_keywords_increase_score(self):
        analyzer = NewsAnalyzer()
        # 고위험 키워드 포함
        high_risk = [_make_article(title="삼성전자 파산 위기 소송 제재")]
        # 일반 뉴스
        low_risk = [_make_article(url="https://b.com/2", title="삼성전자 신제품 출시")]

        result_high = GdeltSearchResult(
            query_terms=["삼성전자"], timespan="7d",
            total_articles=1, articles=high_risk,
        )
        result_low = GdeltSearchResult(
            query_terms=["삼성전자"], timespan="7d",
            total_articles=1, articles=low_risk,
        )

        analyzed_high = analyzer.analyze(result_high, SAMSUNG)
        analyzed_low = analyzer.analyze(result_low, SAMSUNG)

        risk_high = analyzer.score_risks(analyzed_high, SAMSUNG)
        risk_low = analyzer.score_risks(analyzed_low, SAMSUNG)

        assert risk_high.avg_risk_score > risk_low.avg_risk_score
