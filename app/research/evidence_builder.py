"""Evidence builder: collects data from selected sources and builds evidence.

CLAUDE.md 규칙:
- 공식성과 우선순위를 지킨다
- 답변에서 사실과 해석을 분리한다
- 모든 중요한 주장에 근거를 남긴다
"""

import logging
from datetime import datetime, timezone

from app.providers.gdelt import GdeltProvider
from app.schemas.common import (
    CompanyIdentifier,
    DataSource,
    EvidenceItem,
    ProviderQuery,
)
from app.schemas.news import GdeltSearchResult
from app.schemas.risk import GeopoliticalRiskSummary
from app.services.company_resolver import CompanyResolver
from app.services.news_analyzer import NewsAnalyzer

logger = logging.getLogger(__name__)


class EvidenceBundle:
    """수집된 evidence 모음."""

    def __init__(self) -> None:
        self.items: list[EvidenceItem] = []
        self.gdelt_result: GdeltSearchResult | None = None
        self.geopolitical_risk: GeopoliticalRiskSummary | None = None
        self.sources_used: list[DataSource] = []
        self.errors: list[str] = []

    def add_item(self, item: EvidenceItem) -> None:
        self.items.append(item)

    def add_error(self, source: DataSource, error: str) -> None:
        self.errors.append(f"[{source.value}] {error}")


class EvidenceBuilder:
    """멀티소스 evidence 수집/통합."""

    def __init__(self) -> None:
        self._gdelt = GdeltProvider()
        self._news_analyzer = NewsAnalyzer()
        self._company_resolver = CompanyResolver()

    async def build(
        self,
        company: CompanyIdentifier,
        sources: list[DataSource],
        query_text: str = "",
        timespan: str = "7d",
        keywords: list[str] | None = None,
    ) -> EvidenceBundle:
        """지정된 소스에서 데이터 수집."""
        bundle = EvidenceBundle()

        for source in sources:
            try:
                if source == DataSource.GDELT:
                    await self._collect_gdelt(bundle, company, timespan, keywords or [])
                    bundle.sources_used.append(DataSource.GDELT)
                elif source in (DataSource.KIS, DataSource.DART, DataSource.KIND_KRX, DataSource.ECOS):
                    # 스텁: 아직 미구현
                    bundle.add_error(source, "Provider not yet implemented")
                else:
                    bundle.add_error(source, "Unknown source")
            except Exception as e:
                logger.error("Error collecting from %s: %s", source.value, e)
                bundle.add_error(source, str(e))

        return bundle

    async def _collect_gdelt(
        self,
        bundle: EvidenceBundle,
        company: CompanyIdentifier,
        timespan: str,
        keywords: list[str],
    ) -> None:
        """GDELT에서 뉴스 수집 + 분석."""
        query = ProviderQuery(
            company=company,
            keywords=keywords,
            timespan=timespan,
        )

        # 1. 검색 + 정규화
        result = await self._gdelt.search_and_normalize(query)

        # 2. Dedup + 이벤트 그룹핑
        result = self._news_analyzer.analyze(result, company)

        # 3. 리스크 scoring
        risk_summary = self._news_analyzer.score_risks(result, company)

        bundle.gdelt_result = result
        bundle.geopolitical_risk = risk_summary

        # 4. Evidence items 생성
        for event in result.events:
            bundle.add_item(EvidenceItem(
                source=DataSource.GDELT,
                source_detail=f"GDELT event: {event.representative_title[:80]}",
                timestamp=event.first_seen,
                summary=f"{event.representative_title} ({event.article_count}건, "
                        f"{len(event.unique_domains)}개 매체)",
                confidence=0.6 if any(a.is_direct_mention for a in event.articles) else 0.3,
            ))

        logger.info(
            "GDELT: %d articles → %d events, avg risk %.2f",
            result.total_articles,
            len(result.events),
            risk_summary.avg_risk_score,
        )
