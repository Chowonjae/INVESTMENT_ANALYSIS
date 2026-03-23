"""Research query planner: intent classification and source selection.

CLAUDE.md 규칙:
- 질문 의도를 먼저 분류한다
- 질문에 필요한 소스만 선택한다
"""

from app.schemas.common import DataSource, QueryIntent

# 의도별 키워드 매핑
_INTENT_KEYWORDS: dict[QueryIntent, list[str]] = {
    QueryIntent.COMPANY_OVERVIEW: ["회사", "기업", "뭐하는", "개요", "소개", "overview"],
    QueryIntent.EARNINGS_ANALYSIS: ["실적", "매출", "이익", "영업이익", "순이익", "분기", "연간", "earnings", "revenue"],
    QueryIntent.FILING_ANALYSIS: ["공시", "보고서", "사업보고서", "분기보고서", "filing"],
    QueryIntent.VALUATION_CHECK: ["밸류에이션", "PER", "PBR", "시총", "적정가", "valuation", "가치"],
    QueryIntent.RISK_REVIEW: ["리스크", "위험", "risk", "문제", "이슈"],
    QueryIntent.NEWS_SUMMARY: ["뉴스", "최근", "소식", "동향", "news"],
    QueryIntent.GEOPOLITICAL_RISK: ["지정학", "중국", "미국", "관세", "제재", "전쟁", "geopolitical", "공급망", "수출규제"],
    QueryIntent.PEER_COMPARISON: ["비교", "경쟁사", "동종", "peer", "vs"],
    QueryIntent.THESIS_BUILDING: ["투자포인트", "투자", "매수", "매도", "관점", "thesis", "전망"],
}

# 의도별 필요 소스
_INTENT_SOURCES: dict[QueryIntent, list[DataSource]] = {
    QueryIntent.COMPANY_OVERVIEW: [DataSource.DART, DataSource.KIS, DataSource.GDELT],
    QueryIntent.EARNINGS_ANALYSIS: [DataSource.DART, DataSource.KIS],
    QueryIntent.FILING_ANALYSIS: [DataSource.DART],
    QueryIntent.VALUATION_CHECK: [DataSource.KIS, DataSource.DART],
    QueryIntent.RISK_REVIEW: [DataSource.KIND_KRX, DataSource.DART, DataSource.GDELT],
    QueryIntent.NEWS_SUMMARY: [DataSource.GDELT],
    QueryIntent.GEOPOLITICAL_RISK: [DataSource.GDELT, DataSource.ECOS],
    QueryIntent.PEER_COMPARISON: [DataSource.KIS, DataSource.DART],
    QueryIntent.THESIS_BUILDING: [DataSource.DART, DataSource.KIS, DataSource.GDELT, DataSource.ECOS],
}


class ResearchPlanner:
    """질문 의도 분류 및 소스 선택."""

    def classify_intent(self, query: str) -> QueryIntent:
        """키워드 매칭 기반 의도 분류. 여러 의도가 매칭되면 점수 높은 것 선택."""
        q_lower = query.lower()
        scores: dict[QueryIntent, int] = {}

        for intent, keywords in _INTENT_KEYWORDS.items():
            score = sum(1 for kw in keywords if kw in q_lower)
            if score > 0:
                scores[intent] = score

        if not scores:
            return QueryIntent.COMPANY_OVERVIEW  # 기본값

        return max(scores, key=scores.get)  # type: ignore[arg-type]

    def select_sources(self, intent: QueryIntent) -> list[DataSource]:
        """의도에 따라 필요한 데이터 소스 선택."""
        return _INTENT_SOURCES.get(intent, [DataSource.GDELT])

    def plan(self, query: str) -> tuple[QueryIntent, list[DataSource]]:
        """의도 분류 + 소스 선택을 한번에."""
        intent = self.classify_intent(query)
        sources = self.select_sources(intent)
        return intent, sources
