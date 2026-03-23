"""Risk scoring schemas following CLAUDE.md rules."""

from pydantic import BaseModel, Field


class RiskDimensions(BaseModel):
    """6차원 리스크 점수 (0~1)."""
    relevance: float = Field(0.0, ge=0.0, le=1.0, description="회사 직접 관련성")
    credibility: float = Field(0.0, ge=0.0, le=1.0, description="출처 신뢰도")
    freshness: float = Field(0.0, ge=0.0, le=1.0, description="최신성")
    severity: float = Field(0.0, ge=0.0, le=1.0, description="사건 강도")
    exposure: float = Field(0.0, ge=0.0, le=1.0, description="기업 노출도")
    market_linkage: float = Field(0.0, ge=0.0, le=1.0, description="시장 연결 가능성")

    @property
    def risk_score(self) -> float:
        """CLAUDE.md 가중치 공식."""
        return (
            0.30 * self.severity
            + 0.25 * self.exposure
            + 0.20 * self.relevance
            + 0.15 * self.credibility
            + 0.10 * self.freshness
        )


class NewsRiskAssessment(BaseModel):
    """하나의 뉴스 이벤트에 대한 리스크 평가."""
    event_id: str
    title: str
    dimensions: RiskDimensions
    risk_score: float = 0.0
    risk_label: str = ""
    explanation: str = ""

    def model_post_init(self, __context: object) -> None:
        self.risk_score = self.dimensions.risk_score
        if not self.risk_label:
            self.risk_label = self._label_from_score(self.risk_score)

    @staticmethod
    def _label_from_score(score: float) -> str:
        if score >= 0.7:
            return "HIGH"
        elif score >= 0.4:
            return "MEDIUM"
        return "LOW"


class GeopoliticalRiskSummary(BaseModel):
    """전체 지정학/뉴스 리스크 요약."""
    company_name: str
    total_events: int = 0
    high_risk_count: int = 0
    medium_risk_count: int = 0
    low_risk_count: int = 0
    avg_risk_score: float = 0.0
    top_risks: list[NewsRiskAssessment] = Field(default_factory=list)
    overall_risk_label: str = ""
    summary_text: str = ""
