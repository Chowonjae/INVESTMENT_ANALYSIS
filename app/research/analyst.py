"""Analyst response composer: evidence → research memo.

CLAUDE.md 리서치 답변 표준 포맷 7섹션을 생성한다.
MVP: 템플릿 기반 포맷팅. 향후 LLM 요약 추가.
"""

from datetime import datetime, timezone

from app.research.evidence_builder import EvidenceBundle
from app.schemas.common import CompanyIdentifier, DataSource, QueryIntent
from app.schemas.research import (
    ConfidenceLevel,
    RecentEvent,
    ResearchResponse,
    RiskFactor,
)


class ResearchAnalyst:
    """Evidence → 리서치 메모 변환."""

    def compose(
        self,
        company: CompanyIdentifier,
        query: str,
        intent: QueryIntent,
        bundle: EvidenceBundle,
    ) -> ResearchResponse:
        """EvidenceBundle을 리서치 응답 포맷으로 변환."""
        response = ResearchResponse(
            company=company,
            query=query,
            intent=intent,
            sources_used=bundle.sources_used,
            evidence_items=bundle.items,
        )

        # GDELT 결과가 있으면 뉴스/지정학 섹션 채우기
        if bundle.gdelt_result and bundle.geopolitical_risk:
            self._fill_from_gdelt(response, bundle)

        # 미구현 소스 알림
        if bundle.errors:
            response.checkpoints.extend(
                f"[미구현] {err}" for err in bundle.errors
            )

        # 확신도 결정
        response.confidence = self._determine_confidence(bundle)

        # 결론 생성
        response.conclusion = self._generate_conclusion(response, bundle)

        return response

    def _fill_from_gdelt(self, response: ResearchResponse, bundle: EvidenceBundle) -> None:
        """GDELT 결과로 뉴스/지정학 관련 섹션 채우기."""
        risk = bundle.geopolitical_risk
        result = bundle.gdelt_result

        if not risk or not result:
            return

        # 3. 최근 이벤트
        for event in result.events[:10]:
            response.recent_events.append(RecentEvent(
                date=event.first_seen,
                event_type="뉴스",
                content=event.representative_title,
                impact=f"{event.article_count}건 보도, {len(event.unique_domains)}개 매체",
                source=DataSource.GDELT,
            ))

        # 2. 핵심 근거 (상위 리스크)
        for top_risk in risk.top_risks[:3]:
            response.key_evidence.append(
                f"[{top_risk.risk_label}] {top_risk.title} "
                f"(risk score: {top_risk.risk_score:.2f})"
            )

        # 5. 리스크 요인
        for top_risk in risk.top_risks[:5]:
            response.risk_factors.append(RiskFactor(
                category="뉴스/지정학",
                description=top_risk.title,
                severity=top_risk.risk_label,
                source=DataSource.GDELT,
            ))

        # 지정학 리스크 요약
        risk.summary_text = (
            f"총 {risk.total_events}건의 뉴스 이벤트 감지. "
            f"고위험 {risk.high_risk_count}건, 중위험 {risk.medium_risk_count}건, "
            f"저위험 {risk.low_risk_count}건. "
            f"평균 리스크 점수: {risk.avg_risk_score:.2f}. "
            f"종합 판단: {risk.overall_risk_label}."
        )
        response.geopolitical_risk = risk

        # 6. 해석
        response.interpretation = self._build_interpretation(risk)

    @staticmethod
    def _build_interpretation(risk) -> str:
        """리스크 요약 기반 해석 텍스트."""
        if risk.overall_risk_label == "HIGH":
            return (
                "GDELT 뉴스 분석 결과 고위험 이벤트가 감지되었습니다. "
                "다만 뉴스만으로 확정적 판단은 불가하며, "
                "DART 공시 및 KIND/KRX 거래 상태와 교차검증이 필요합니다."
            )
        elif risk.overall_risk_label == "MEDIUM":
            return (
                "중간 수준의 뉴스 이벤트가 감지되었습니다. "
                "직접적 영향 여부는 공시와 재무 데이터를 통해 확인해야 합니다."
            )
        return (
            "현재 GDELT 기준 뉴스 리스크는 낮은 수준입니다. "
            "다만 뉴스 부재가 리스크 부재를 의미하지는 않습니다."
        )

    @staticmethod
    def _determine_confidence(bundle: EvidenceBundle) -> ConfidenceLevel:
        """사용 가능한 소스 수에 따른 확신도."""
        implemented_sources = [s for s in bundle.sources_used if s == DataSource.GDELT]
        if len(implemented_sources) >= 3:
            return ConfidenceLevel.HIGH
        elif len(implemented_sources) >= 2:
            return ConfidenceLevel.MEDIUM
        return ConfidenceLevel.LOW

    @staticmethod
    def _generate_conclusion(response: ResearchResponse, bundle: EvidenceBundle) -> str:
        """한 줄 결론 생성."""
        company_name = response.company.company_name
        risk = bundle.geopolitical_risk

        if not risk:
            return f"{company_name}에 대한 뉴스 데이터가 부족합니다. 추가 소스 확인이 필요합니다."

        if risk.overall_risk_label == "HIGH":
            top = risk.top_risks[0].title if risk.top_risks else "고위험 이벤트"
            return (
                f"{company_name}에 대해 고위험 뉴스 이벤트({top})가 감지되었습니다. "
                f"공시 확인 및 추가 분석이 권고됩니다."
            )
        elif risk.overall_risk_label == "MEDIUM":
            return (
                f"{company_name} 관련 중간 수준의 뉴스 이벤트가 있습니다. "
                f"총 {risk.total_events}건 중 주요 리스크를 모니터링할 필요가 있습니다."
            )
        return (
            f"{company_name} 관련 최근 뉴스 리스크는 낮은 수준입니다. "
            f"총 {risk.total_events}건의 뉴스가 감지되었으나 심각한 이슈는 없습니다."
        )
