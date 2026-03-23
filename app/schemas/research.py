"""Research response schemas following CLAUDE.md standard format."""

from datetime import datetime, timezone
from enum import Enum

from pydantic import BaseModel, Field

from app.schemas.common import CompanyIdentifier, DataSource, EvidenceItem, QueryIntent
from app.schemas.risk import GeopoliticalRiskSummary


class ConfidenceLevel(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class RecentEvent(BaseModel):
    """최근 공시/뉴스/이벤트 항목."""
    date: datetime | None = None
    event_type: str = ""
    content: str = ""
    impact: str = ""
    source: DataSource = DataSource.GDELT


class RiskFactor(BaseModel):
    """리스크 요인."""
    category: str = Field(..., description="공시/거래/뉴스/거시 등")
    description: str = ""
    severity: str = ""
    source: DataSource = DataSource.GDELT


class ResearchResponse(BaseModel):
    """리서치 애널리스트 메모 표준 포맷 (CLAUDE.md 섹션 7개)."""

    # 메타
    company: CompanyIdentifier
    query: str
    intent: QueryIntent
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    sources_used: list[DataSource] = Field(default_factory=list)

    # 1. 한 줄 결론
    conclusion: str = ""

    # 2. 핵심 근거
    key_evidence: list[str] = Field(default_factory=list)

    # 3. 최근 공시/뉴스/이벤트
    recent_events: list[RecentEvent] = Field(default_factory=list)

    # 4. 재무 및 시장 데이터 요약 (MVP: 텍스트)
    financial_summary: str = ""

    # 5. 리스크 요인
    risk_factors: list[RiskFactor] = Field(default_factory=list)

    # 6. 해석과 체크포인트
    interpretation: str = ""
    checkpoints: list[str] = Field(default_factory=list)

    # 7. 확신도
    confidence: ConfidenceLevel = ConfidenceLevel.LOW

    # 내부 evidence (답변 근거 추적)
    evidence_items: list[EvidenceItem] = Field(default_factory=list, exclude=True)

    # 지정학 리스크 요약
    geopolitical_risk: GeopoliticalRiskSummary | None = None
