"""News analysis: dedup, event grouping, risk scoring.

CLAUDE.md 규칙:
- 기사 개수보다 이벤트 밀도를 본다
- 중복 기사/신디케이션 제거
- 동일 이벤트를 하나로 묶는다
- 최근성, 출처 신뢰도, 기업 관련성, 지정학 심각도를 점수화
- "뉴스가 많다"와 "회사 영향이 크다"를 동일시하지 않는다
"""

import hashlib
import logging
from datetime import datetime, timezone
from difflib import SequenceMatcher

from app.schemas.common import CompanyIdentifier
from app.schemas.news import GdeltSearchResult, NewsArticle, NewsEvent
from app.schemas.risk import (
    GeopoliticalRiskSummary,
    NewsRiskAssessment,
    RiskDimensions,
)

logger = logging.getLogger(__name__)

# 제목 유사도 임계값 (이 이상이면 동일 이벤트로 간주)
TITLE_SIMILARITY_THRESHOLD = 0.65

# 같은 이벤트로 묶을 시간 창 (시간)
EVENT_TIME_WINDOW_HOURS = 48

# 주요 언론사 도메인 → 높은 credibility
CREDIBLE_DOMAINS: set[str] = {
    "reuters.com", "bloomberg.com", "ft.com", "wsj.com", "nytimes.com",
    "bbc.com", "bbc.co.uk", "cnbc.com", "apnews.com",
    "chosun.com", "donga.com", "hani.co.kr", "khan.co.kr",
    "mk.co.kr", "mt.co.kr", "sedaily.com", "hankyung.com",
    "yna.co.kr", "yonhapnews.co.kr", "newsis.com",
    "edaily.co.kr", "etnews.com", "zdnet.co.kr",
}

# 고위험 키워드 (severity 판단)
HIGH_SEVERITY_KEYWORDS: list[str] = [
    "파산", "부도", "상장폐지", "소송", "제재", "리콜", "폭발", "사망",
    "횡령", "배임", "분식", "감리", "압수수색", "구속", "기소",
    "전쟁", "제재", "금수", "봉쇄", "embargo", "sanction",
    "bankruptcy", "lawsuit", "fraud", "recall", "explosion",
]

# 시장 연결 키워드
MARKET_LINKAGE_KEYWORDS: list[str] = [
    "실적", "매출", "영업이익", "순이익", "주가", "공시", "배당",
    "증자", "감자", "인수", "합병", "M&A", "IPO",
    "earnings", "revenue", "profit", "stock", "dividend",
]


class NewsAnalyzer:
    """뉴스 분석: dedup → event grouping → scoring."""

    def analyze(
        self,
        search_result: GdeltSearchResult,
        company: CompanyIdentifier,
    ) -> GdeltSearchResult:
        """전체 분석 파이프라인: dedup → group → 결과 반환."""
        # 1. URL 기반 완전 중복 제거
        deduped = self._dedup_by_url(search_result.articles)

        # 2. 기업 관련성 태깅
        deduped = self._tag_relevance(deduped, company)

        # 3. 이벤트 그룹핑
        events = self._group_into_events(deduped)

        search_result.articles = deduped
        search_result.events = events
        search_result.total_articles = len(deduped)
        return search_result

    def score_risks(
        self,
        search_result: GdeltSearchResult,
        company: CompanyIdentifier,
    ) -> GeopoliticalRiskSummary:
        """이벤트별 리스크 점수 계산 후 요약 생성."""
        assessments: list[NewsRiskAssessment] = []

        for event in search_result.events:
            dims = self._compute_dimensions(event, company)
            assessment = NewsRiskAssessment(
                event_id=event.event_id,
                title=event.representative_title,
                dimensions=dims,
            )
            assessments.append(assessment)

        # 정렬: risk_score 내림차순
        assessments.sort(key=lambda a: a.risk_score, reverse=True)

        high = sum(1 for a in assessments if a.risk_label == "HIGH")
        medium = sum(1 for a in assessments if a.risk_label == "MEDIUM")
        low = sum(1 for a in assessments if a.risk_label == "LOW")
        avg = sum(a.risk_score for a in assessments) / len(assessments) if assessments else 0.0

        overall = "HIGH" if high > 0 else ("MEDIUM" if medium > 0 else "LOW")

        return GeopoliticalRiskSummary(
            company_name=company.company_name,
            total_events=len(assessments),
            high_risk_count=high,
            medium_risk_count=medium,
            low_risk_count=low,
            avg_risk_score=round(avg, 3),
            top_risks=assessments[:5],
            overall_risk_label=overall,
        )

    # ── Dedup ──

    @staticmethod
    def _dedup_by_url(articles: list[NewsArticle]) -> list[NewsArticle]:
        """URL 기반 완전 중복 제거."""
        seen_urls: set[str] = set()
        result: list[NewsArticle] = []
        for article in articles:
            url_key = article.url.split("?")[0].rstrip("/")  # query string 무시
            if url_key not in seen_urls:
                seen_urls.add(url_key)
                result.append(article)
        return result

    @staticmethod
    def _tag_relevance(articles: list[NewsArticle], company: CompanyIdentifier) -> list[NewsArticle]:
        """기사 제목에서 기업명 직접 언급 여부 태깅."""
        search_names = [company.company_name.lower()]
        if company.company_name_en:
            search_names.append(company.company_name_en.lower())
        if company.short_name:
            search_names.append(company.short_name.lower())

        for article in articles:
            title_lower = article.title.lower()
            for name in search_names:
                if name in title_lower:
                    article.is_direct_mention = True
                    article.relevance_keywords.append(name)
        return articles

    # ── Event Grouping ──

    def _group_into_events(self, articles: list[NewsArticle]) -> list[NewsEvent]:
        """제목 유사도 + 시간 창 기반 이벤트 그룹핑."""
        if not articles:
            return []

        # 시간순 정렬
        sorted_articles = sorted(articles, key=lambda a: a.published_at)
        groups: list[list[NewsArticle]] = []
        used: set[int] = set()

        for i, article in enumerate(sorted_articles):
            if i in used:
                continue
            group = [article]
            used.add(i)

            for j in range(i + 1, len(sorted_articles)):
                if j in used:
                    continue
                candidate = sorted_articles[j]

                # 시간 창 체크
                time_diff = abs((candidate.published_at - article.published_at).total_seconds())
                if time_diff > EVENT_TIME_WINDOW_HOURS * 3600:
                    continue

                # 제목 유사도 체크
                similarity = SequenceMatcher(
                    None, article.title.lower(), candidate.title.lower()
                ).ratio()
                if similarity >= TITLE_SIMILARITY_THRESHOLD:
                    group.append(candidate)
                    used.add(j)

            groups.append(group)

        # 그룹 → NewsEvent 변환
        events: list[NewsEvent] = []
        for group in groups:
            event_id = hashlib.md5(group[0].title.encode()).hexdigest()[:12]
            events.append(NewsEvent(
                event_id=event_id,
                representative_title=group[0].title,
                articles=group,
                first_seen=min(a.published_at for a in group),
                last_seen=max(a.published_at for a in group),
            ))

        return events

    # ── Scoring ──

    def _compute_dimensions(
        self, event: NewsEvent, company: CompanyIdentifier
    ) -> RiskDimensions:
        """이벤트에 대한 6차원 리스크 점수 계산."""
        title = event.representative_title.lower()
        has_direct = any(a.is_direct_mention for a in event.articles)

        # relevance
        relevance = 0.9 if has_direct else 0.4

        # credibility
        credible_count = sum(
            1 for d in event.unique_domains if d in CREDIBLE_DOMAINS
        )
        credibility = min(1.0, 0.5 + 0.15 * credible_count)

        # freshness (30일 감쇠)
        now = datetime.now(timezone.utc)
        days_old = max(0, (now - event.last_seen).total_seconds() / 86400)
        freshness = max(0.0, 1.0 - days_old / 30.0)

        # severity (키워드 기반)
        severity_hits = sum(1 for kw in HIGH_SEVERITY_KEYWORDS if kw in title)
        severity = min(1.0, 0.2 + 0.25 * severity_hits)

        # exposure (MVP: 기사 수 기반 근사치)
        exposure = min(1.0, 0.3 + 0.1 * event.article_count)

        # market_linkage
        linkage_hits = sum(1 for kw in MARKET_LINKAGE_KEYWORDS if kw in title)
        market_linkage = min(1.0, 0.2 + 0.2 * linkage_hits)

        return RiskDimensions(
            relevance=round(relevance, 2),
            credibility=round(credibility, 2),
            freshness=round(freshness, 2),
            severity=round(severity, 2),
            exposure=round(exposure, 2),
            market_linkage=round(market_linkage, 2),
        )
